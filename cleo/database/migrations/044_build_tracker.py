"""
Migration 044: extend the issues table into a build tracker.

Approved by Brandon 2026-07-31. Adds four additive columns so the Issues page
can host rewire tasks alongside field-reported issues (docs/property-rewire-plan.md):

- kind        'issue' (default) | 'task'. Existing rows stay issues.
- phase       Which plan bucket a task belongs to: 'P0'..'P5', 'rulebook',
              'stray'. NULL for plain issues.
- doc_ref     Pointer into the docs library, e.g. 'property-contract.md#open-items'.
              Renders as a link to the Library tab.
- blocked_by  Optional id of the issue/task that must resolve first.

Additive + idempotent: checks pragma table_info before each ALTER. CRM table —
never rebuilt by the compiler; these columns persist.

Usage:
    .venv/bin/python cleo/database/migrations/044_build_tracker.py [db_path]
    (defaults to data/cleo.db)
"""

import os
import sqlite3
import sys

NEW_COLUMNS = [
    ("kind",       "TEXT NOT NULL DEFAULT 'issue'"),
    ("phase",      "TEXT"),
    ("doc_ref",    "TEXT"),
    ("blocked_by", "INTEGER"),
]


def migrate(conn):
    print("Migration 044: extending issues into build tracker...")
    existing = {r[1] for r in conn.execute("PRAGMA table_info(issues)")}
    for name, decl in NEW_COLUMNS:
        if name in existing:
            print(f"  {name}: already present, skipping")
            continue
        conn.execute(f"ALTER TABLE issues ADD COLUMN {name} {decl}")
        print(f"  {name}: added")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_issues_kind ON issues(kind)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_issues_phase ON issues(phase)")
    conn.commit()
    print("Migration 044 complete.")


if __name__ == "__main__":
    default = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "cleo.db")
    db_path = sys.argv[1] if len(sys.argv) > 1 else default
    print(f"DB: {os.path.abspath(db_path)}")
    conn = sqlite3.connect(db_path)
    migrate(conn)
    conn.close()
