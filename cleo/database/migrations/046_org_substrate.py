"""
Migration 046: organization substrate (Gate B).

Approved by Brandon 2026-08-04 (Gate B calibration session). Creates the
CRM-class org tables — persistent stored rulings, NEVER dropped or rebuilt
by the compiler:

  organizations        — one row per org (ORG_NNNNN), display name, status,
                         known_flag, spine/flags/exclusions/inputs JSON from
                         the calibration run that produced it.
  org_memberships      — one row per {entity → org} ruling, keyed on the
                         entity FINGERPRINT (survives rebuilds; the specific
                         fix for the wrong-keyed evidence that killed
                         discovery v1). verdict lifecycle:
                         NULL (proposed) → 'confirmed' | 'struck'.
                         Struck rows are KEPT — a strike is a negative ruling
                         that blocks re-suggestion. Never delete.
  org_inbox            — daily-drip suggestions for genuinely new entities
                         with spine evidence. Never auto-attaches.
  entity_alias_rulings — variant fingerprint → canonical fingerprint merges
                         (typos, parser fragments). Judgments, not facts, so
                         they persist here rather than being derived.

The DERIVED entity registry (entities, entity_appearances) is created by
schema.py / the compiler entities pass, not here — this migration is only
the persistent half.

Usage:
    .venv/bin/python cleo/database/migrations/046_org_substrate.py [db_path]
"""

import os
import sqlite3
import sys

DDL = """
CREATE TABLE IF NOT EXISTS organizations (
    org_id          TEXT PRIMARY KEY,           -- ORG_NNNNN (app_meta counter)
    org_slug        TEXT NOT NULL UNIQUE,
    display_name    TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'proposed'
                    CHECK (status IN ('proposed','confirmed','dark')),
    known_flag      INTEGER NOT NULL DEFAULT 0, -- 1 = known-engaged (exclude filter)
    seed            TEXT,
    spine_json      TEXT,                       -- addresses/contacts/phones/discriminativeness
    flags_json      TEXT,
    exclusions_json TEXT,
    inputs_json     TEXT,                       -- inputs_consulted transparency block
    run_at          TEXT,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS org_memberships (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id          TEXT NOT NULL REFERENCES organizations(org_id),
    ent_fingerprint TEXT NOT NULL,              -- join key to entities.fingerprint
    entity_name     TEXT NOT NULL,              -- verbatim registered name at ruling time
    role            TEXT,                       -- owner_side | trade_name | care_of | company | ...
    class           TEXT,                       -- skyline_named / holdco/SPV / jv:* / name_fragment
    membership_kind TEXT NOT NULL DEFAULT 'sole'
                    CHECK (membership_kind IN ('sole','jv')),
    jv_partner      TEXT,                       -- partner org family, when kind = 'jv'
    evidence_json   TEXT,
    explanation     TEXT,
    verdict         TEXT CHECK (verdict IN (NULL,'confirmed','struck')),
    ruled_by        TEXT,
    ruled_at        TEXT,
    struck_reason   TEXT,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now')),
    UNIQUE (org_id, ent_fingerprint)
);
CREATE INDEX IF NOT EXISTS idx_org_memberships_fp ON org_memberships(ent_fingerprint);
CREATE INDEX IF NOT EXISTS idx_org_memberships_org ON org_memberships(org_id);

CREATE TABLE IF NOT EXISTS org_inbox (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ent_fingerprint TEXT NOT NULL,
    entity_name     TEXT,
    suggested_org_id TEXT REFERENCES organizations(org_id),
    evidence_json   TEXT,
    status          TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open','attached','dismissed')),
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS entity_alias_rulings (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    alias_fingerprint     TEXT NOT NULL UNIQUE,
    canonical_fingerprint TEXT NOT NULL,
    reason                TEXT,
    ruled_by              TEXT,
    ruled_at              TEXT DEFAULT (datetime('now'))
);
"""


def migrate(conn):
    print("Migration 046: organization substrate (CRM tables)...")
    conn.executescript(DDL)
    for t in ("organizations", "org_memberships", "org_inbox", "entity_alias_rulings"):
        n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t}: present ({n} rows)")
    conn.commit()
    print("Migration 046 complete.")


if __name__ == "__main__":
    db = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(__file__), "..", "..", "..", "data", "cleo.db")
    conn = sqlite3.connect(db)
    try:
        migrate(conn)
    finally:
        conn.close()
