"""
Migration 045: persist engagement history across compiles.

Approved by Brandon 2026-07-31 (display-audit finding, contacts trace C.13):
contacts.last_engaged_date and contacts.hubspot_id lived only on the derived
`contacts` table, which drop_derived_tables() rebuilds every compile — so every
compile silently reset engagement history ("Never contacted") while the status
badge (which IS persisted in contact_field_overrides) still said engaged.

This migration:
1. Adds last_engaged_date + hubspot_id columns to contact_field_overrides
   (additive, idempotent).
2. Backfills them from the live `contacts` rows so currently-held dates are
   safe before the next compile.

Companion code changes (same commit):
- writer.py Pass 2 restores both fields from overrides.
- contacts.py /engage and activities.py auto-engage mirror the date into
  overrides at write time.

Usage:
    .venv/bin/python cleo/database/migrations/045_engagement_overrides.py [db_path]
"""

import os
import sqlite3
import sys

NEW_COLUMNS = [
    ("last_engaged_date", "TEXT"),
    ("hubspot_id", "TEXT"),
]


def migrate(conn):
    print("Migration 045: engagement overrides...")
    existing = {r[1] for r in conn.execute("PRAGMA table_info(contact_field_overrides)")}
    for name, decl in NEW_COLUMNS:
        if name in existing:
            print(f"  {name}: already present, skipping")
        else:
            conn.execute(f"ALTER TABLE contact_field_overrides ADD COLUMN {name} {decl}")
            print(f"  {name}: added")

    # Backfill from live contacts rows. COALESCE keeps any value already in
    # overrides (none can exist on first run; safe on re-runs).
    cur = conn.execute(
        """
        INSERT INTO contact_field_overrides (contact_id, last_engaged_date, hubspot_id, updated_by)
        SELECT c.id, c.last_engaged_date, c.hubspot_id, 'migration-045'
        FROM contacts c
        WHERE c.last_engaged_date IS NOT NULL OR c.hubspot_id IS NOT NULL
        ON CONFLICT(contact_id) DO UPDATE SET
            last_engaged_date = COALESCE(contact_field_overrides.last_engaged_date,
                                         excluded.last_engaged_date),
            hubspot_id        = COALESCE(contact_field_overrides.hubspot_id,
                                         excluded.hubspot_id),
            updated_at        = datetime('now')
        """
    )
    conn.commit()

    # Recovery: past compiles already wiped contacts.last_engaged_date (that is
    # the bug this migration fixes), so the live column may be entirely NULL.
    # The activities log is persistent and the auto-engage rule stamped the date
    # at the FIRST activity (WHERE status='pool' guard = stamp-once), so the
    # value the system would have held is MIN(happened_at) per contact.
    # Rebuild it for every contact that has activities but no persisted date.
    conn.execute(
        """
        INSERT INTO contact_field_overrides (contact_id, last_engaged_date, updated_by)
        SELECT a.contact_id, MIN(a.happened_at), 'migration-045-recovery'
        FROM activities a
        WHERE a.contact_id IS NOT NULL
        GROUP BY a.contact_id
        ON CONFLICT(contact_id) DO UPDATE SET
            last_engaged_date = COALESCE(contact_field_overrides.last_engaged_date,
                                         excluded.last_engaged_date),
            updated_at        = datetime('now')
        """
    )
    # Push recovered dates back onto the live contacts rows too.
    conn.execute(
        """
        UPDATE contacts SET last_engaged_date = (
            SELECT cfo.last_engaged_date FROM contact_field_overrides cfo
            WHERE cfo.contact_id = contacts.id
        )
        WHERE last_engaged_date IS NULL
          AND id IN (SELECT contact_id FROM contact_field_overrides
                     WHERE last_engaged_date IS NOT NULL)
        """
    )
    conn.commit()
    n = conn.execute(
        "SELECT COUNT(*) FROM contact_field_overrides WHERE last_engaged_date IS NOT NULL"
    ).fetchone()[0]
    n_live = conn.execute(
        "SELECT COUNT(*) FROM contacts WHERE last_engaged_date IS NOT NULL"
    ).fetchone()[0]
    print(f"  Persisted last_engaged_date for {n} contact(s); live rows updated: {n_live}")


if __name__ == "__main__":
    default = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "cleo.db")
    db_path = sys.argv[1] if len(sys.argv) > 1 else default
    print(f"DB: {os.path.abspath(db_path)}")
    conn = sqlite3.connect(db_path)
    migrate(conn)
    conn.close()
