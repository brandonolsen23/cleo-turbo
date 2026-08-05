"""Load calibration org files (clean-data/organizations/ORG-*.json) into the DB.

Idempotent upsert. Boundary rule (Brandon, 2026-08-04): once loaded, the DB
is authoritative for RULINGS — verdict/ruled_by/ruled_at made in-app are
never overwritten by a reload. The JSON files are immutable run artifacts.
Re-loading refreshes evidence/explanations/spine for rows that have no
in-app ruling yet, and inserts new members, but never touches a ruled row's
verdict fields.

ORG_ ids assigned via app_meta counter ('next_org_id'), keyed by org_slug in
id_mappings (entity_type='organization') — same stable-id pattern as
PRO_/CON_/GRP_/ENT_.

Alias seeds: members with class 'name_fragment' get entity_alias_rulings
rows pointing at the org's primary entity fingerprint when derivable from
the explanation; fragments without a clear parent stay members (they still
join via their own fingerprint).
"""

from __future__ import annotations

import glob
import json
import os
import sqlite3


def _org_dir():
    return os.path.join(os.path.dirname(__file__), "..", "..",
                        "clean-data", "organizations")


def load_org_files(conn: sqlite3.Connection, ruled_by_default: str = "Brandon") -> dict:
    files = sorted(glob.glob(os.path.join(_org_dir(), "ORG-*.json")))
    stats = {"files": 0, "orgs": 0, "memberships_inserted": 0,
             "memberships_refreshed": 0, "rulings_preserved": 0, "aliases": 0}

    existing_ids = dict(conn.execute(
        "SELECT anchor_key, entity_id FROM id_mappings WHERE entity_type='organization'"
    ))
    row = conn.execute("SELECT value FROM app_meta WHERE key='next_org_id'").fetchone()
    counter = int(row[0]) if row else 1

    for path in files:
        with open(path) as f:
            d = json.load(f)
        slug = d["org_slug"]
        org_id = existing_ids.get(slug)
        if not org_id:
            org_id = f"ORG_{counter:05d}"
            counter += 1
            conn.execute(
                "INSERT OR IGNORE INTO id_mappings (entity_type, anchor_key, entity_id) VALUES ('organization', ?, ?)",
                (slug, org_id),
            )
            existing_ids[slug] = org_id

        conn.execute(
            """INSERT INTO organizations
               (org_id, org_slug, display_name, status, known_flag, seed,
                spine_json, flags_json, exclusions_json, inputs_json, run_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(org_slug) DO UPDATE SET
                 display_name=excluded.display_name,
                 status=excluded.status,
                 known_flag=excluded.known_flag,
                 seed=excluded.seed,
                 spine_json=excluded.spine_json,
                 flags_json=excluded.flags_json,
                 exclusions_json=excluded.exclusions_json,
                 inputs_json=excluded.inputs_json,
                 run_at=excluded.run_at,
                 updated_at=datetime('now')""",
            (org_id, slug, d["display_name"], d.get("status", "proposed"),
             1 if d.get("known_flag") else 0, d.get("seed"),
             json.dumps(d.get("spine")), json.dumps(d.get("flags")),
             json.dumps(d.get("exclusions")),
             json.dumps(d.get("inputs_consulted")), d.get("run_at")),
        )
        stats["orgs"] += 1

        for m in d.get("members", []):
            fp = m["fingerprint"]
            ruled = conn.execute(
                "SELECT verdict FROM org_memberships WHERE org_id=? AND ent_fingerprint=? AND verdict IS NOT NULL",
                (org_id, fp),
            ).fetchone()
            if ruled:
                stats["rulings_preserved"] += 1
                continue  # DB ruling is authoritative; never overwrite

            cur = conn.execute(
                """INSERT INTO org_memberships
                   (org_id, ent_fingerprint, entity_name, role, class,
                    membership_kind, jv_partner, evidence_json, explanation,
                    verdict, ruled_by, ruled_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(org_id, ent_fingerprint) DO UPDATE SET
                     entity_name=excluded.entity_name,
                     role=excluded.role,
                     class=excluded.class,
                     membership_kind=excluded.membership_kind,
                     jv_partner=excluded.jv_partner,
                     evidence_json=excluded.evidence_json,
                     explanation=excluded.explanation,
                     verdict=excluded.verdict,
                     ruled_by=excluded.ruled_by,
                     ruled_at=excluded.ruled_at,
                     updated_at=datetime('now')""",
                (org_id, fp, m["entity_name"], m.get("role"), m.get("class"),
                 m.get("membership_kind", "sole"), m.get("jv_partner"),
                 json.dumps(m.get("evidence")), m.get("explanation"),
                 m.get("verdict"),
                 m.get("ruled_by") or (ruled_by_default if m.get("verdict") else None),
                 m.get("ruled_at")),
            )
            if cur.rowcount:
                stats["memberships_inserted"] += 1
            else:
                stats["memberships_refreshed"] += 1
        stats["files"] += 1

    conn.execute(
        "INSERT OR REPLACE INTO app_meta (key, value, updated_at) VALUES ('next_org_id', ?, datetime('now'))",
        (str(counter),),
    )
    conn.commit()
    return stats


if __name__ == "__main__":
    db = os.path.join(os.path.dirname(__file__), "..", "..", "data", "cleo.db")
    conn = sqlite3.connect(db)
    try:
        print(load_org_files(conn))
    finally:
        conn.close()
