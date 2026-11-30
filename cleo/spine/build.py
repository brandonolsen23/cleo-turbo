"""
Spine builder — turns clean-data/ into identity and link tables.

Zero API calls. Everything read here is already on disk:

    clean-data/rt/        126,664  clean records
    clean-data/parcels/   125,643  ARN -> polygon geometry
    clean-data/geocodes/  116,092  query -> lat/lng + 44 attributes
    clean-data/osm/        50,779  branded POIs
    clean-data/gw/          1,034  parcel / owner / sales history
    engines/rt/pipeline/parcel_links/   resolver signals, incl. discarded candidates

Order matters. Identities are minted before links so a link can never reference
a key that does not exist.

Usage:
    python -m cleo.spine.build              # full rebuild
    python -m cleo.spine.build --limit 500  # smoke test on a slice
"""

import argparse
import glob
import json
import os
import sys
import time
from datetime import datetime, timezone

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from cleo.database.connection import get_connection
from cleo.resolver.geocode_cache import cache_read_safe
from cleo.spine import roles as R
from cleo.spine.keys import (
    address_key,
    address_key_for,
    is_mintable_address,
    legal_key,
    normalize_city,
    parcel_key,
    pin_key,
)
from cleo.spine.schema import rebuild_spine_tables, spine_counts
from cleo.compiler.entities import entity_fingerprint

CLEAN = os.path.join(PROJECT_ROOT, "clean-data")
RT_DIR = os.path.join(CLEAN, "rt")
GW_DIR = os.path.join(CLEAN, "gw")
OSM_DIR = os.path.join(CLEAN, "osm")
PARCEL_DIR = os.path.join(CLEAN, "parcels")
PARCEL_LINKS = os.path.join(PROJECT_ROOT, "engines", "rt", "pipeline", "parcel_links")

NOW = datetime.now(timezone.utc).isoformat()
BATCH = 5000


class Accumulator:
    """Buffers rows and flushes in batches. Identities dedupe by key."""

    def __init__(self, conn):
        self.conn = conn
        self.addresses = {}
        self.pins = {}
        self.parcels = {}
        self.legals = {}
        self.links = []
        self.rejects = []
        self.n_links = 0
        self.n_rejects = 0

    # -- identities ---------------------------------------------------
    def address(self, key, **fields):
        if key not in self.addresses:
            self.addresses[key] = fields

    def pin(self, key, display, has_more=False):
        cur = self.pins.get(key)
        if cur is None:
            self.pins[key] = {"display": display, "has_more": int(bool(has_more))}
        elif has_more:
            cur["has_more"] = 1

    def parcel(self, key, **fields):
        cur = self.parcels.get(key)
        if cur is None:
            self.parcels[key] = fields
        elif fields.get("has_geometry") and not cur.get("has_geometry"):
            self.parcels[key] = fields

    def legal(self, key, **fields):
        if key not in self.legals:
            self.legals[key] = fields

    # -- links --------------------------------------------------------
    def link(self, source_type, source_id, identity_type, identity_key,
             role, method, evidence=None):
        self.links.append((
            source_type, source_id, identity_type, identity_key, role, method,
            R.confidence_for(method),
            json.dumps(evidence) if evidence is not None else None,
            NOW,
        ))
        self.n_links += 1
        if len(self.links) >= BATCH:
            self.flush_links()

    def reject(self, source_type, source_id, raw_line, reason):
        self.rejects.append((source_type, source_id, raw_line, reason, NOW))
        self.n_rejects += 1
        if len(self.rejects) >= BATCH:
            self.flush_rejects()

    # -- flush --------------------------------------------------------
    def flush_links(self):
        if self.links:
            self.conn.executemany(
                "INSERT INTO links (source_type, source_id, identity_type, "
                "identity_key, role, method, confidence, evidence_json, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)", self.links)
            self.links = []

    def flush_rejects(self):
        if self.rejects:
            self.conn.executemany(
                "INSERT INTO link_rejects (source_type, source_id, raw_line, "
                "reason, created_at) VALUES (?,?,?,?,?)", self.rejects)
            self.rejects = []

    def flush_identities(self):
        self.conn.executemany(
            "INSERT OR IGNORE INTO identity_address (address_key, city, normalized, "
            "display, street_number, street_name, street_suffix, street_direction, "
            "suite_type, suite_number, region, postal, postal_source, address_type, "
            "geocodable, is_variation_of, geocode_string) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(k, v["city"], v["normalized"], v["display"], v["street_number"],
              v["street_name"], v["street_suffix"], v["street_direction"],
              v["suite_type"], v["suite_number"], v["region"], v["postal"],
              v["postal_source"], v["address_type"], v["geocodable"],
              v["is_variation_of"], v.get("geocode_string"))
             for k, v in self.addresses.items()])
        self.conn.executemany(
            "INSERT OR IGNORE INTO identity_pin (pin, display, has_more) VALUES (?,?,?)",
            [(k, v["display"], v["has_more"]) for k, v in self.pins.items()])
        self.conn.executemany(
            "INSERT OR IGNORE INTO identity_parcel (arn, geometry_json, centroid_lat, "
            "centroid_lng, area_sqm, municipality, attributes_json, has_geometry, source) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            [(k, v.get("geometry_json"), v.get("centroid_lat"), v.get("centroid_lng"),
              v.get("area_sqm"), v.get("municipality"), v.get("attributes_json"),
              int(bool(v.get("has_geometry"))), v.get("source"))
             for k, v in self.parcels.items()])
        self.conn.executemany(
            "INSERT OR IGNORE INTO identity_legal (legal_key, key_class, plan, "
            "plan_type, concession, municipality, unit_type, unit_number, "
            "needs_township) VALUES (?,?,?,?,?,?,?,?,?)",
            [(k, v["key_class"], v.get("plan"), v.get("plan_type"),
              v.get("concession"), v.get("municipality"), v.get("unit_type"),
              v.get("unit_number"), v.get("needs_township", 0))
             for k, v in self.legals.items()])
        self.conn.commit()

    def flush_all(self):
        self.flush_links()
        self.flush_rejects()
        self.conn.commit()


# ------------------------------------------------------------------ helpers

def _iter_json(directory, limit=None):
    files = sorted(glob.glob(os.path.join(directory, "*.json")))
    if limit:
        files = files[:limit]
    for path in files:
        try:
            with open(path) as f:
                d = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue
        # GW lane writes [record, parcel_link] pairs since Aug 7 2026.
        if isinstance(d, list):
            rec = next((x for x in d if isinstance(x, dict) and "assessments" in x), None)
            link = next((x for x in d if isinstance(x, dict) and "resolved_arn" in x), None)
            if rec is None:
                continue
            if link is not None and "parcel" not in rec:
                rec["parcel"] = {k: link.get(k) for k in ("resolved_arn", "method", "parcel_file")}
            d = rec
        yield d


def _addr_identity_fields(a, city, region, postal, postal_source, key,
                          variation_of=None, geocode_string=None):
    comp = a.get("components") or {}
    scoped_city, normalized = key.split("|", 1)
    return dict(
        city=scoped_city, normalized=normalized,
        geocode_string=geocode_string or a.get("geocode_string"),
        display=a.get("display", ""),
        street_number=comp.get("street_number", ""),
        street_name=comp.get("street_name", ""),
        street_suffix=comp.get("street_suffix", ""),
        street_direction=comp.get("street_direction", ""),
        suite_type=comp.get("suite_type", ""),
        suite_number=comp.get("suite_number", ""),
        region=region, postal=postal, postal_source=postal_source,
        address_type=a.get("type"),
        geocodable=int(bool(a.get("geocodable"))),
        is_variation_of=variation_of,
    )


def _legal_identity_fields(raw_key, scoped_key, key_class, city):
    body = raw_key
    plan = concession = unit_type = unit_number = None
    if ":" in body:
        head, tail = body.split(":", 1)
        for prefix in ("PT", "LOT", "BLK", "L", "U"):
            if tail.startswith(prefix):
                unit_type, unit_number = prefix, tail[len(prefix):]
                break
        else:
            unit_type, unit_number = None, tail
        if head.startswith("CONC"):
            concession = head[4:]
        else:
            plan = head
    else:
        if body.startswith("CONC"):
            concession = body[4:]
        else:
            plan = body
    return dict(
        key_class=key_class, plan=plan, plan_type=None, concession=concession,
        municipality=normalize_city(city) if key_class == "concession" else None,
        unit_type=unit_type, unit_number=unit_number, needs_township=0,
    )


# --------------------------------------------------------------- RT records

def build_rt(acc, limit=None, verbose=True):
    n = 0
    t0 = time.time()
    for d in _iter_json(RT_DIR, limit):
        sid = d.get("source_id")
        if not sid:
            continue
        n += 1
        prop = d.get("property") or {}
        site = d.get("site") or {}
        city = prop.get("city") or ""
        region = prop.get("region") or ""
        postal = prop.get("postal") or ""

        # --- property addresses + range variants ---------------------
        for a in prop.get("addresses", []):
            key = address_key_for(a, city)
            if key is None:
                acc.reject("rt", sid, a.get("original", ""),
                           "legal_or_no_street_name")
                continue
            acc.address(key, **_addr_identity_fields(
                a, city, region, postal, "rt_export_transaction", key))
            acc.link("rt", sid, "address", key, R.PROPERTY_ADDRESS, R.M_RT_RAW,
                     {"raw": a.get("original", ""),
                      "group_index": a.get("group_index"),
                      "group_role": a.get("group_role")})
            for v in a.get("variations", []):
                vkey = address_key(city, v.get("search_key"))
                if not vkey or vkey == key:
                    continue
                acc.address(vkey, **_addr_identity_fields(
                    a, city, region, postal, "rt_export_transaction", vkey,
                    variation_of=key, geocode_string=v.get("geocode_string")))
                acc.link("rt", sid, "address", vkey, R.ADDRESS_VARIANT,
                         R.M_VARIANT, {"parent": key,
                                       "display": v.get("display")})

        # --- mailing addresses (side-level) --------------------------
        for side, role in (("buyer", R.MAILING_ADDRESS_BUYER),
                           ("seller", R.MAILING_ADDRESS_SELLER)):
            blk = (d.get(side) or {}).get("address") or {}
            ks = blk.get("search_keys") or []
            if not ks:
                continue
            mcity = blk.get("city") or ""
            # Mailing blocks go through the SAME junk rule as property
            # addresses — otherwise rural-route numbers like "884" mint an
            # identity that property addresses would be rejected for.
            if not is_mintable_address({
                "type": "street_address",
                "components": blk.get("components") or {},
                "search_keys": ks,
            }):
                acc.reject("rt", sid, blk.get("display", ""), "mailing_no_street_name")
                continue
            mkey = address_key(mcity, ks[0])
            if not mkey:
                acc.reject("rt", sid, blk.get("display", ""), "mailing_no_city")
                continue
            parties = [p.get("name") for p in (d.get(side) or {}).get("parties", [])
                       if p.get("name")]
            acc.address(mkey, city=normalize_city(mcity), normalized=ks[0],
                        display=blk.get("display", ""),
                        street_number=(blk.get("components") or {}).get("street_number", ""),
                        street_name=(blk.get("components") or {}).get("street_name", ""),
                        street_suffix=(blk.get("components") or {}).get("street_suffix", ""),
                        street_direction=(blk.get("components") or {}).get("street_direction", ""),
                        suite_type=(blk.get("components") or {}).get("suite_type", ""),
                        suite_number=(blk.get("components") or {}).get("suite_number", ""),
                        region="", postal=blk.get("postal", ""),
                        postal_source="rt_party_block", address_type="street_address",
                        geocodable=1, is_variation_of=None,
                        geocode_string=blk.get("geocode_string"))
            # Party ref only when the side is unambiguous — one org.
            acc.link("rt", sid, "address", mkey, role, R.M_RT_RAW,
                     {"side": side,
                      "party": parties[0] if len(parties) == 1 else None,
                      "n_parties": len(parties)})

        # --- PIN ------------------------------------------------------
        p = (site.get("pin") or {})
        pk = pin_key(p.get("api_format"))
        if pk:
            acc.pin(pk, p.get("display", ""), p.get("has_more"))
            acc.link("rt", sid, "pin", pk, R.SITE_PIN, R.M_RT_RAW,
                     {"display": p.get("display"), "has_more": p.get("has_more")})

        # --- ARN stated on the record ---------------------------------
        ak = parcel_key((site.get("arn") or {}).get("api_format"))
        if ak:
            acc.parcel(ak, source="rt_stated", has_geometry=0)
            acc.link("rt", sid, "parcel", ak, R.SITE_ARN, R.M_RT_RAW, None)

        # --- legal parts ----------------------------------------------
        for raw in site.get("legal_keys") or []:
            k, cls = legal_key(raw, city)
            if not k:
                acc.reject("rt", sid, raw, "concession_without_city")
                continue
            acc.legal(k, **_legal_identity_fields(raw, k, cls, city))
            acc.link("rt", sid, "legal", k, R.LEGAL_PART,
                     R.method_for_legal(cls), {"raw_key": raw})

        if verbose and n % 20000 == 0:
            print(f"    rt {n:,}  links={acc.n_links:,}  ({time.time()-t0:.0f}s)",
                  flush=True)
    return n


# --------------------------------------------------------------- GW records

def build_gw(acc, limit=None):
    n = 0
    for d in _iter_json(GW_DIR, limit):
        sid = d.get("source_id")
        if not sid:
            continue
        n += 1
        pk = pin_key(d.get("pin"))
        if pk:
            acc.pin(pk, str(d.get("pin") or ""))
            acc.link("gw", sid, "pin", pk, R.GW_PIN, R.M_GW_RAW, None)
        prop = d.get("property") or {}
        # GW keeps the ARN in two places, neither of them property.arn:
        #   parcel.resolved_arn        20-digit, the resolved parcel
        #   assessments[].arn_api      20-digit, per assessment row
        # Capture both — an assessment ARN that differs from the resolved one
        # is a real signal, not noise.
        arns = []
        # site.arn is the unified identifier object, not a bare string —
        # unwrap it the same way the RT path does.
        resolved = parcel_key(((d.get("site") or {}).get("arn") or {}))
        if resolved:
            arns.append((resolved, "gw_resolved"))
        for a in d.get("assessments") or []:
            ak2 = parcel_key(a.get("arn_api") or a.get("arn"))
            if ak2 and ak2 != resolved:
                arns.append((ak2, "gw_assessment"))
        seen_arn = set()
        for ak, why in arns:
            if ak in seen_arn:
                continue
            seen_arn.add(ak)
            acc.parcel(ak, source="gw_stated", has_geometry=0)
            acc.link("gw", sid, "parcel", ak, R.GW_PARCEL, R.M_GW_RAW, {"from": why})
        # Addresses now carry the same search_keys RT produces (unified
        # 2026-08-06), so GW and RT key identically for the same building.
        # Previously this lowercased the display string, which agreed only
        # when GW happened to spell words out.
        city = prop.get("city") or prop.get("municipality") or ""

        # Every address GW stated, not just the MPAC one. 28.6% of records
        # disagree between the top of the record and the municipal line.
        entries = prop.get("addresses") or []
        if not entries and (prop.get("search_keys") or []):
            entries = [{
                "display": prop.get("display_address", ""),
                "city": city,
                "postal": prop.get("postal", ""),
                "components": prop.get("components") or {},
                "search_keys": prop.get("search_keys") or [],
                "variations": prop.get("variations") or [],
                "geocodable": prop.get("geocodable"),
                "geocode_string": prop.get("geocode_string"),
                "source_field": "gw_mpac",
            }]

        for entry in entries:
            ks = entry.get("search_keys") or []
            acity = entry.get("city") or city
            if not ks or not acity:
                continue
            akey = address_key(acity, ks[0])
            if not akey:
                continue
            comp = entry.get("components") or {}
            acc.address(akey, city=normalize_city(acity), normalized=ks[0],
                        display=entry.get("display", ""),
                        street_number=comp.get("street_number", ""),
                        street_name=comp.get("street_name", ""),
                        street_suffix=comp.get("street_suffix", ""),
                        street_direction=comp.get("street_direction", ""),
                        suite_type=comp.get("suite_type", ""),
                        suite_number=comp.get("suite_number", ""),
                        region="", postal=entry.get("postal", ""),
                        postal_source="gw_parcel", address_type="street_address",
                        geocodable=int(bool(entry.get("geocodable"))),
                        is_variation_of=None,
                        geocode_string=entry.get("geocode_string"))
            acc.link("gw", sid, "address", akey, R.GW_ADDRESS, R.M_GW_RAW,
                     {"source_field": entry.get("source_field"),
                      "raw": entry.get("original", "")})
            for v in entry.get("variations") or []:
                vkey = address_key(acity, v.get("search_key"))
                if not vkey or vkey == akey:
                    continue
                acc.address(vkey, city=normalize_city(acity),
                            normalized=v.get("search_key"),
                            display=v.get("display", ""),
                            street_number=comp.get("street_number", ""),
                            street_name=comp.get("street_name", ""),
                            street_suffix=comp.get("street_suffix", ""),
                            street_direction=comp.get("street_direction", ""),
                            suite_type="", suite_number="",
                            region="", postal=entry.get("postal", ""),
                            postal_source="gw_parcel",
                            address_type="street_address", geocodable=1,
                            is_variation_of=akey,
                            geocode_string=v.get("geocode_string"))
                acc.link("gw", sid, "address", vkey, R.ADDRESS_VARIANT,
                         R.M_VARIANT, {"parent": akey})

        # Owner mailing address — the corporate HQ. Stored and queryable, but
        # excluded from parcel traversal by its role.
        om = d.get("owner_mailing") or {}
        oks = om.get("search_keys") or []
        if oks and om.get("display_city"):
            okey = address_key(om["display_city"], oks[0])
            if okey:
                ocomp = om.get("components") or {}
                acc.address(okey, city=normalize_city(om["display_city"]),
                            normalized=oks[0],
                            display=om.get("display_street", ""),
                            street_number=ocomp.get("street_number", ""),
                            street_name=ocomp.get("street_name", ""),
                            street_suffix=ocomp.get("street_suffix", ""),
                            street_direction=ocomp.get("street_direction", ""),
                            suite_type=ocomp.get("suite_type", ""),
                            suite_number=ocomp.get("suite_number", ""),
                            region="", postal=om.get("postal_code", ""),
                            postal_source="gw_owner_mailing",
                            address_type="street_address",
                            geocodable=int(bool(om.get("geocodable"))),
                            is_variation_of=None,
                            geocode_string=om.get("geocode_string"))
                acc.link("gw", sid, "address", okey, R.MAILING_ADDRESS_OWNER,
                         R.M_GW_RAW,
                         {"owner": (d.get("owner") or {}).get("name"),
                          "raw": om.get("original", "")})

        # Who is on title. Each party gets its own link — the owners block
        # already split them, so "THE TDL GROUP CORP.; MIKE HUTCHINSON
        # PROPERTIES INCORPORATED" becomes two assertions, not one fused
        # entity. Recorded as an identity_address-free party role: it says who
        # owns the land, never where the land is, so it is excluded from
        # parcel traversal.
        # Owners are NOT emitted here. They come from entity_appearances via
        # load_party_links() below — one writer, one place. Emitting them here
        # too duplicated the same assertion in two tables, which is exactly the
        # drift this whole exercise exists to prevent.

        # Legal descriptions, parsed with the GW dialect.
        site = d.get("site") or {}
        muni = prop.get("municipality") or city
        for raw in site.get("legal_keys") or []:
            k, cls = legal_key(raw, muni)
            if not k:
                acc.reject("gw", sid, raw, "concession_without_city")
                continue
            acc.legal(k, **_legal_identity_fields(raw, k, cls, muni))
            acc.link("gw", sid, "legal", k, R.LEGAL_PART,
                     R.method_for_legal(cls), {"raw_key": raw})
    return n


# -------------------------------------------------------------- OSM records

def build_osm(acc, limit=None):
    n = 0
    for d in _iter_json(OSM_DIR, limit):
        sid = d.get("source_id") or d.get("osm_id")
        if not sid:
            continue
        n += 1
        ak = parcel_key(d.get("arn"))
        if ak:
            acc.parcel(ak, source="osm_resolved", has_geometry=0)
            acc.link("osm", str(sid), "parcel", ak, R.POI_LOCATED_AT, R.M_OSM,
                     {"name": d.get("name"), "brand": d.get("brand")})
    return n


# ------------------------------------------------------------- parcel geometry

def load_parcels(acc, limit=None, verbose=True):
    """125,643 cached polygons. The only source that mints geometry."""
    n = 0
    t0 = time.time()
    for d in _iter_json(PARCEL_DIR, limit):
        arn = parcel_key(d.get("arn"))
        if not arn:
            continue
        n += 1
        cen = d.get("centroid") or [None, None]
        acc.parcel(arn,
                   geometry_json=json.dumps(d.get("geometry")) if d.get("geometry") else None,
                   centroid_lat=cen[0] if len(cen) > 0 else None,
                   centroid_lng=cen[1] if len(cen) > 1 else None,
                   area_sqm=None,
                   municipality=None,
                   attributes_json=json.dumps(d.get("attributes")) if d.get("attributes") else None,
                   has_geometry=1 if d.get("geometry") else 0,
                   source="parcel_cache")
        if verbose and n % 40000 == 0:
            print(f"    parcels {n:,} ({time.time()-t0:.0f}s)", flush=True)
    return n


# ------------------------------------------------------------ party links

def load_party_links(acc, conn):
    """Bring every party assertion onto the spine from entity_appearances.

    THE MERGE. `links` is the single spine. It is built from clean-data for
    location assertions and from entity_appearances for party assertions —
    the same pattern, one table, one role vocabulary, one traversal.

    entity_appearances stays as the party source-of-record so Gate B and
    discovery_v2 keep working unchanged; the flow is strictly one-directional
    (entity_appearances -> links), so there is a single writer and the two
    cannot disagree. When Gate B retires entity_appearances, this reads from
    wherever it goes instead and nothing else moves.

    Keyed on the entity fingerprint, so a party link joins straight to
    `entities.fingerprint` — which is what lets a question like "which parcels
    does this company touch" cross from the party half to the location half in
    one hop.
    """
    rows = conn.execute(
        "SELECT fingerprint, source_id, side, role, raw_name, sale_date "
        "FROM entity_appearances"
    ).fetchall()
    for fp, sid, side, role, raw, sale_date in rows:
        if not fp:
            continue
        source_type = "gw" if str(sid).startswith("GW") else "rt"
        acc.link(source_type, sid, "entity", fp, f"party_{role}", R.M_PARTY,
                 {"name": raw, "side": side, "bucket": role,
                  "sale_date": sale_date})
    return len(rows)


# ------------------------------------------------------ resolver candidates

def load_resolver_links(acc, limit=None):
    """Recover what the resolver saw, including what it discarded.

    RT79077 alone recovers 4 candidate ARNs the resolver considered and threw
    away because its output contract is one ARN.
    """
    kept = cands = 0
    for d in _iter_json(PARCEL_LINKS, limit):
        sid = d.get("rt_id")
        if not sid:
            continue
        chosen = parcel_key(d.get("resolved_arn"))
        if chosen:
            acc.parcel(chosen, source="resolver", has_geometry=0)
            acc.link("rt", sid, "parcel", chosen, R.RESOLVED_PARCEL, R.M_RESOLVER,
                     {"method": d.get("method"), "pip_verified": d.get("pip_verified"),
                      "confidence": d.get("confidence")})
            kept += 1
        seen = set()
        for s in d.get("signals") or []:
            cand = parcel_key(s.get("candidate_arn"))
            if not cand or cand == chosen or cand in seen:
                continue
            seen.add(cand)
            acc.parcel(cand, source="resolver_candidate", has_geometry=0)
            acc.link("rt", sid, "parcel", cand, R.CANDIDATE_PARCEL,
                     R.M_RESOLVER_CANDIDATE,
                     {"signal_source": s.get("source"),
                      "signal_confidence": s.get("confidence"),
                      "details": (s.get("details") or "")[:200]})
            cands += 1
    return kept, cands


# ------------------------------------------------------------ geocode attach

def attach_geocodes(conn, verbose=True):
    """Read the 116,092 cached geocodes onto address identities.

    A geocode gives coordinates, never an ARN — the cached results carry no ARN
    field at all. So this writes lat/lng onto the address identity and NEVER
    mints identity_parcel. Only PIP-confirmed geometry mints a parcel.
    """
    rows = conn.execute(
        "SELECT address_key, city, normalized, geocode_string FROM identity_address "
        "WHERE geocodable = 1").fetchall()
    hits = misses = 0
    updates = []
    t0 = time.time()
    for i, r in enumerate(rows, 1):
        key, city, normalized, gstr = r[0], r[1], r[2], r[3]
        res = None
        # The exact cached query first; reconstructions only as a fallback.
        for query in (gstr,
                      f"{normalized}, {city}, Ontario, Canada",
                      normalized):
            if not query:
                continue
            res = cache_read_safe(query)
            if res:
                break
        if not res:
            misses += 1
            continue
        hits += 1
        updates.append((res.get("lat"), res.get("lng"), res.get("addr_type"),
                        res.get("loc_name"), res.get("score"), key))
        if len(updates) >= BATCH:
            conn.executemany(
                "UPDATE identity_address SET lat=?, lng=?, geocode_addr_type=?, "
                "geocode_loc_name=?, geocode_score=? WHERE address_key=?", updates)
            conn.commit()
            updates = []
        if verbose and i % 40000 == 0:
            print(f"    geocode {i:,}/{len(rows):,} hits={hits:,} "
                  f"({time.time()-t0:.0f}s)", flush=True)
    if updates:
        conn.executemany(
            "UPDATE identity_address SET lat=?, lng=?, geocode_addr_type=?, "
            "geocode_loc_name=?, geocode_score=? WHERE address_key=?", updates)
    conn.commit()
    return hits, misses


def update_link_counts(conn):
    for table, col in (("identity_address", "address_key"),
                       ("identity_pin", "pin"),
                       ("identity_parcel", "arn"),
                       ("identity_legal", "legal_key")):
        itype = {"identity_address": "address", "identity_pin": "pin",
                 "identity_parcel": "parcel", "identity_legal": "legal"}[table]
        conn.execute(
            f"UPDATE {table} SET n_links = ("
            f"  SELECT COUNT(*) FROM links WHERE links.identity_type = '{itype}' "
            f"  AND links.identity_key = {table}.{col})")
    conn.commit()


# ------------------------------------------------------------------- driver

def build(limit=None, verbose=True):
    t0 = time.time()
    conn = get_connection()
    if verbose:
        print("Spine build — rebuilding tables")
    rebuild_spine_tables(conn)
    acc = Accumulator(conn)

    if verbose:
        print("  RT records...")
    n_rt = build_rt(acc, limit, verbose)
    if verbose:
        print(f"  GW records...")
    n_gw = build_gw(acc, limit)
    if verbose:
        print(f"  OSM records...")
    n_osm = build_osm(acc, limit)
    if verbose:
        print(f"  parcel geometry...")
    n_parcels = load_parcels(acc, limit, verbose)
    if verbose:
        print(f"  resolver links...")
    kept, cands = load_resolver_links(acc, limit)

    if verbose:
        print("  writing identities...")
    acc.flush_identities()
    acc.flush_all()

    if verbose:
        print("  party links from entity_appearances...")
    n_party = load_party_links(acc, conn)
    acc.flush_all()

    if verbose:
        print("  attaching cached geocodes...")
    hits, misses = attach_geocodes(conn, verbose)

    if verbose:
        print("  counting links per identity...")
    update_link_counts(conn)

    counts = spine_counts(conn)
    elapsed = time.time() - t0
    if verbose:
        print()
        print(f"Done in {elapsed:.0f}s")
        print(f"  rt={n_rt:,} gw={n_gw:,} osm={n_osm:,} parcels={n_parcels:,}")
        print(f"  resolver: {kept:,} resolved, {cands:,} candidates recovered")
        print(f"  party links: {n_party:,}")
        print(f"  geocodes attached: {hits:,} hit, {misses:,} miss")
        print(f"  rejects: {acc.n_rejects:,}")
        for t, c in counts.items():
            print(f"    {t:<18} {c:,}")
    return counts


def main():
    ap = argparse.ArgumentParser(description="Build the spine from clean-data/")
    ap.add_argument("--limit", type=int, help="only first N files per source")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    build(limit=args.limit, verbose=not args.quiet)


if __name__ == "__main__":
    main()
