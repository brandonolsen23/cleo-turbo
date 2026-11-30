"""Entity registry pass (Gate B).

Builds the DERIVED entity registry — `entities` + `entity_appearances` —
from the compiled DB. One entity row per distinct registered name seen in
any identity bucket; one appearance row per sighting.

Sources (per the organization contract §1):
  transaction_parties.party_name  (contact_id IS NULL → org-side rows) role=owner_side
  transactions.{seller,buyer}_trade_name                               role=trade_name
  transactions.{seller,buyer}_care_of                                  role=care_of
  transactions.{seller,buyer}_companies_json                           role=company
  transactions.{seller,buyer}_law_firms_json   (NON-identity, tagged)  role=law_firm
  gw_assessments.owner_name                                            role=gw_owner

ENT_ ids are stable across compiles via the id_mappings SYSTEM table
(entity_type='entity', anchor_key=fingerprint), the same pattern PRO_/CON_/
GRP_ use. Counter lives in app_meta ('next_ent_id').

The fingerprint function here MUST stay in sync with the calibration run
files in clean-data/organizations/ (organization-contract §3b): UPPERCASE,
strip punctuation except & ( ) - and whitespace, collapse spaces. Legal
suffixes are KEPT — "X Holdings Inc" and "X Holdings (II) Inc" are distinct
registered entities.

Callable standalone (no full compile needed):
    .venv/bin/python -m cleo.compiler.entities
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from collections import Counter, defaultdict

_FP_STRIP = re.compile(r"[^\w\s&()-]")


from cleo.parties import split_parties


def entity_fingerprint(name: str) -> str:
    """Canonical entity fingerprint. Keep in sync with calibration files."""
    if not name:
        return ""
    return " ".join(_FP_STRIP.sub("", name.upper()).split()).strip()


_CLEAN_GW = os.path.join(
    os.path.dirname(__file__), "..", "..", "clean-data", "gw")


def _iter_gw_clean():
    """Yield (gw_id, clean record) for GW. Silent when clean-data is absent."""
    if not os.path.isdir(_CLEAN_GW):
        return
    for fname in sorted(os.listdir(_CLEAN_GW)):
        if not fname.endswith(".json") or fname.startswith("_"):
            continue
        try:
            with open(os.path.join(_CLEAN_GW, fname)) as f:
                rec = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue
        # GW lane writes [record, parcel_link] pairs since Aug 7 2026.
        if isinstance(rec, list):
            rec = next((x for x in rec if isinstance(x, dict) and "assessments" in x), None)
            if rec is None:
                continue
        if rec.get("source_id"):
            yield rec["source_id"], rec


def _iter_gw_owner_blocks():
    for gw_id, rec in _iter_gw_clean():
        block = rec.get("owners")
        if block:
            yield gw_id, block


def _iter_gw_last_sale_parties():
    for gw_id, rec in _iter_gw_clean():
        ls = rec.get("last_sale") or {}
        name = (ls.get("party_to") or "").strip()
        if name:
            yield gw_id, name, ls.get("date")


def _parse_json_array(raw):
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return [str(x) for x in val if x] if isinstance(val, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def run_entities_pass(conn: sqlite3.Connection) -> dict:
    """Rebuild entities + entity_appearances. Idempotent."""
    print("Entities pass: building the entity registry...")
    conn.executescript(
        "DELETE FROM entity_appearances; DELETE FROM entities;"
    )

    appearances = []  # (fingerprint, source_id, side, role, raw_name, sale_date)

    # sale_date lookup for first/last_seen
    dates = dict(conn.execute("SELECT source_id, sale_date FROM transactions"))

    # 1. Owner-side party names (org rows: contact_id IS NULL)
    #
    # Split here — and ONLY here among the RT buckets. owner_side answers "who
    # owns this", the same question as GW's owner field the splitter was
    # calibrated on. The other RT buckets (care_of, law_firm, trade_name,
    # company) are free text carrying capacities, departments, professional
    # descriptors and addresses:
    #
    #   Aird & Berlis LLP, Barristers & Solicitors
    #   Price Waterhouse Ltd, as Receiver of Bramalea Inc
    #   Ontario Realty Corp, RE Branch
    #
    # Splitting those mints entities that were never registered. Measured on
    # the corpus: splitting all buckets touched 1,015 appearance rows and was
    # wrong roughly half the time; owner_side alone touches 74 and is right
    # about 90% of the time. The residual misses are place names
    # ("Christian Science Society, Ottawa, Ontario") and long lists of
    # individuals, both of which read as a second company and cannot be told
    # apart from one without a name gazetteer.
    for sid, side, name in conn.execute(
        """SELECT source_id, side, party_name FROM transaction_parties
           WHERE party_name IS NOT NULL AND party_name != ''
             AND contact_id IS NULL"""
    ):
        for party in split_parties(name) or [{"name": name}]:
            fp = entity_fingerprint(party["name"])
            if fp:
                appearances.append(
                    (fp, sid, side, "owner_side", party["name"], dates.get(sid)))

    # 2-5. Side-level buckets on transactions
    for row in conn.execute(
        """SELECT source_id, sale_date,
                  seller_trade_name, buyer_trade_name,
                  seller_care_of, buyer_care_of,
                  seller_companies_json, buyer_companies_json,
                  seller_law_firms_json, buyer_law_firms_json
           FROM transactions"""
    ):
        (sid, sdate, s_tr, b_tr, s_co, b_co, s_cos, b_cos, s_lf, b_lf) = row
        for side, tr, co, cos, lf in (
            ("seller", s_tr, s_co, s_cos, s_lf),
            ("buyer", b_tr, b_co, b_cos, b_lf),
        ):
            if tr:
                fp = entity_fingerprint(tr)
                if fp:
                    appearances.append((fp, sid, side, "trade_name", tr, sdate))
            if co:
                fp = entity_fingerprint(co)
                if fp:
                    appearances.append((fp, sid, side, "care_of", co, sdate))
            for c in _parse_json_array(cos):
                fp = entity_fingerprint(c)
                if fp:
                    appearances.append((fp, sid, side, "company", c, sdate))
            for f_ in _parse_json_array(lf):
                fp = entity_fingerprint(f_)
                if fp:
                    appearances.append((fp, sid, side, "law_firm", f_, sdate))

    # 6. GW owners — the CURRENT owners of each assessed parcel.
    #
    # Several parties are commonly on title together and GW states them as one
    # string: "THE TDL GROUP CORP, WENDYS RESTAURANTS OF CANADA". Fingerprinted
    # whole that becomes a single entity which owns nothing and matches nobody.
    # Split first. The splitter is deliberately conservative — "DO, TAM MINH"
    # is one person, not two.
    for gw_id, owner in conn.execute(
        "SELECT gw_id, owner_name FROM gw_assessments WHERE owner_name IS NOT NULL AND owner_name != ''"
    ):
        for party in split_parties(owner) or [{"name": owner}]:
            fp = entity_fingerprint(party["name"])
            if fp:
                appearances.append((fp, gw_id, None, "gw_owner", party["name"], None))

    # 6b. GW registry owner names — the AUTHORITATIVE rendering.
    #
    # gw_assessments.owner_name above is the MPAC rendering. GW also states the
    # owners in the land registry block, and 33% of the time the two disagree:
    # registry says "THE CORPORATION OF THE CITY OF KINGSTON", MPAC says
    # "KINGSTON CITY", and MPAC is "N/A" on 267 records where registry has real
    # names. Reading only MPAC meant the authoritative names never became
    # entities at all.
    #
    # These live in clean-data rather than a DB table, so they are read from
    # there. Every rendering is recorded — deciding which to believe is
    # downstream work, not this pass's job.
    for gw_id, block in _iter_gw_owner_blocks():
        for rendering in block.get("renderings") or []:
            field = rendering.get("source_field")
            if field == "gw_mpac":
                continue  # already covered above, from the DB table
            for party in rendering.get("parties") or []:
                fp = entity_fingerprint(party.get("name"))
                if fp:
                    appearances.append(
                        (fp, gw_id, None, f"gw_owner_{field.replace('gw_', '')}",
                         party["name"], None))

    # 6c. GW "Party To" on the summary card — the buyer of the last recorded
    # sale, which is a different fact from who holds title now. They differ on
    # 88% of the records where both exist.
    for gw_id, name, sale_date in _iter_gw_last_sale_parties():
        for p in split_parties(name) or [{"name": name}]:
            fp = entity_fingerprint(p["name"])
            if fp:
                appearances.append(
                    (fp, gw_id, "buyer", "gw_last_sale_party", p["name"], sale_date))

    # 7. GW sales history — PREVIOUS owners, with the date they bought.
    #
    # This is the only place prior ownership exists anywhere in the system.
    # Until 2026-08-06 it was stored in gw_sales_history and never read here,
    # so ~89% of the 1,543 distinct previous owners had no entity at all —
    # they existed as text and joined to nothing.
    #
    # party_to is the party the land went TO, so from that transaction's point
    # of view they are the buyer. Carrying sale_date matters: it is what makes
    # the (date, price, buyer) sale-match join work on the GW side.
    try:
        rows = conn.execute(
            "SELECT gw_id, party_to, sale_date FROM gw_sales_history "
            "WHERE party_to IS NOT NULL AND party_to != ''"
        ).fetchall()
    except sqlite3.OperationalError:
        rows = []
    # 20.7% of sales rows name more than one buyer
    # ("SCOTT, MORLEY - ESTATE; COLES, JANICE MARIE"), so split here too.
    for gw_id, party, sale_date in rows:
        for p in split_parties(party) or [{"name": party}]:
            fp = entity_fingerprint(p["name"])
            if fp:
                appearances.append(
                    (fp, gw_id, "buyer", "gw_sale_party", p["name"], sale_date))

    conn.executemany(
        """INSERT INTO entity_appearances
           (fingerprint, source_id, side, role, raw_name, sale_date)
           VALUES (?,?,?,?,?,?)""",
        appearances,
    )

    # Aggregate into entities, with stable ENT_ ids via id_mappings
    agg = defaultdict(lambda: {"names": Counter(), "roles": set(),
                                "n": 0, "dates": []})
    for fp, sid, side, role, raw, sdate in appearances:
        a = agg[fp]
        a["names"][raw] += 1
        a["roles"].add(role)
        a["n"] += 1
        if sdate:
            a["dates"].append(sdate)

    existing = dict(conn.execute(
        "SELECT anchor_key, entity_id FROM id_mappings WHERE entity_type='entity'"
    ))
    row = conn.execute(
        "SELECT value FROM app_meta WHERE key='next_ent_id'").fetchone()
    counter = int(row[0]) if row else 1

    ent_rows, new_maps = [], []
    for fp, a in agg.items():
        ent_id = existing.get(fp)
        if not ent_id:
            ent_id = f"ENT_{counter:05d}"
            counter += 1
            new_maps.append(("entity", fp, ent_id))
        ent_rows.append((
            ent_id, fp, a["names"].most_common(1)[0][0], a["n"],
            ",".join(sorted(a["roles"])),
            min(a["dates"]) if a["dates"] else None,
            max(a["dates"]) if a["dates"] else None,
        ))

    conn.executemany(
        """INSERT INTO entities
           (ent_id, fingerprint, canonical_name, n_appearances, roles,
            first_seen, last_seen) VALUES (?,?,?,?,?,?,?)""",
        ent_rows,
    )
    if new_maps:
        conn.executemany(
            "INSERT OR IGNORE INTO id_mappings (entity_type, anchor_key, entity_id) VALUES (?,?,?)",
            new_maps,
        )
    conn.execute(
        "INSERT OR REPLACE INTO app_meta (key, value, updated_at) VALUES ('next_ent_id', ?, datetime('now'))",
        (str(counter),),
    )
    conn.commit()
    stats = {"entities": len(ent_rows), "appearances": len(appearances),
             "new_ids": len(new_maps)}
    print(f"  entities: {stats['entities']:,} | appearances: "
          f"{stats['appearances']:,} | new ENT_ ids: {stats['new_ids']:,}")
    return stats


if __name__ == "__main__":
    import os
    db = os.path.join(os.path.dirname(__file__), "..", "..", "data", "cleo.db")
    conn = sqlite3.connect(db)
    try:
        run_entities_pass(conn)
    finally:
        conn.close()
