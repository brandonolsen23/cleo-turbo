#!/usr/bin/env python3
"""
Back up data/cleo.db.

The database is gitignored and exists in exactly one place. Derived tables can
be rebuilt from clean-data/ in a few minutes; these cannot be rebuilt at all:

  - id_mappings (466,317 rows) — every stable PRO_/CON_/GRP_ id. Lose this and
    every id in the app changes on the next compile.
  - app_meta — the id counters themselves.
  - CRM tables — deals, notes, lists, opportunities, labeling verdicts,
    overrides. User-authored, exist nowhere else.

So there are two tiers:

  critical  a small SQLite file holding only the irreplaceable tables.
            Fast, keeps 14 daily copies. This is the one that matters.
  full      a gzipped snapshot of the whole 4.8 GB database. Keeps 2.
            Insurance against total loss; slower and much larger.

Both use SQLite's online .backup API, which is safe to run while the app is
reading or writing. A plain file copy of a live SQLite database is not.

Usage:
    python scripts/backup_db.py                 # critical tier (daily)
    python scripts/backup_db.py --full          # full snapshot (weekly)
    python scripts/backup_db.py --list          # show what exists
"""

import argparse
import gzip
import os
import shutil
import sqlite3
import sys
import time
from datetime import datetime

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.path.join(PROJECT_ROOT, "data", "cleo.db")
BACKUP_ROOT = os.path.expanduser("~/Backups/cleo-turbo")
CRITICAL_DIR = os.path.join(BACKUP_ROOT, "critical")
FULL_DIR = os.path.join(BACKUP_ROOT, "full")

KEEP_CRITICAL = 14
KEEP_FULL = 2

# Tables that cannot be rebuilt from clean-data/.
CRITICAL_TABLES = [
    # stable identity — the single most important thing here
    "id_mappings", "app_meta",
    # CRM, user-authored
    "deals", "lists", "list_members", "group_contacts",
    "contact_notes", "group_notes", "contact_phones", "contact_emails",
    "sell_opportunities", "buy_mandates", "activities", "property_enrichment",
    "brand_overrides", "user_brand_favorites", "group_overrides",
    "group_field_overrides", "contact_field_overrides", "contact_work_history",
    "group_merges", "user_stars", "issues",
    # labeling — hand-curated ground truth
    "labeling_sessions", "labeling_verdicts", "labeling_links",
    "labeling_seeds", "labeling_reviewed_index",
    # discovery decisions a human made
    "auto_group_user_edits", "auto_group_overrides", "auto_anchor_overrides",
    "defining_brands", "entity_alias_rulings",
    # org substrate
    "organizations", "org_memberships", "org_inbox",
    # auth
    "users",
]


def _stamp():
    return datetime.now().strftime("%Y-%m-%d_%H%M")


def _human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{unit}"
        n /= 1024
    return f"{n:.1f}TB"


def _prune(directory, keep, suffix):
    files = sorted(
        (f for f in os.listdir(directory) if f.endswith(suffix)),
        reverse=True,
    )
    for old in files[keep:]:
        os.remove(os.path.join(directory, old))
        print(f"  pruned {old}")


def backup_critical():
    """Copy only the irreplaceable tables into a small standalone SQLite file."""
    os.makedirs(CRITICAL_DIR, exist_ok=True)
    out = os.path.join(CRITICAL_DIR, f"cleo_critical_{_stamp()}.db")

    src = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    dst = sqlite3.connect(out)

    present = {r[0] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    copied = skipped = rows_total = 0

    for table in CRITICAL_TABLES:
        if table not in present:
            skipped += 1
            continue
        ddl = src.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
            (table,)).fetchone()
        if not ddl or not ddl[0]:
            skipped += 1
            continue
        dst.execute(ddl[0])
        rows = src.execute(f"SELECT * FROM {table}").fetchall()
        if rows:
            placeholders = ",".join("?" * len(rows[0]))
            dst.executemany(
                f"INSERT INTO {table} VALUES ({placeholders})",
                [tuple(r) for r in rows])
        rows_total += len(rows)
        copied += 1

    dst.commit()
    dst.execute("VACUUM")
    dst.close()
    src.close()

    size = os.path.getsize(out)
    print(f"  critical: {copied} tables, {rows_total:,} rows -> "
          f"{os.path.basename(out)} ({_human(size)})")
    if skipped:
        print(f"  ({skipped} listed tables not present in this database)")
    _prune(CRITICAL_DIR, KEEP_CRITICAL, ".db")
    return out


def backup_full():
    """Online .backup of the whole database, then gzip it."""
    os.makedirs(FULL_DIR, exist_ok=True)
    stamp = _stamp()
    tmp = os.path.join(FULL_DIR, f"cleo_full_{stamp}.db")
    out = tmp + ".gz"

    src = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    dst = sqlite3.connect(tmp)
    # Online backup — safe while the app is running.
    src.backup(dst)
    dst.close()
    src.close()

    raw = os.path.getsize(tmp)
    with open(tmp, "rb") as fi, gzip.open(out, "wb", compresslevel=6) as fo:
        shutil.copyfileobj(fi, fo, length=8 * 1024 * 1024)
    os.remove(tmp)

    gz = os.path.getsize(out)
    print(f"  full: {_human(raw)} -> {_human(gz)} gzipped "
          f"({os.path.basename(out)})")
    _prune(FULL_DIR, KEEP_FULL, ".gz")
    return out


def list_backups():
    for label, directory in (("critical", CRITICAL_DIR), ("full", FULL_DIR)):
        print(f"{label}:")
        if not os.path.isdir(directory):
            print("  (none)")
            continue
        files = sorted(os.listdir(directory), reverse=True)
        if not files:
            print("  (none)")
        for f in files:
            p = os.path.join(directory, f)
            print(f"  {f}  {_human(os.path.getsize(p))}")


def main():
    ap = argparse.ArgumentParser(description="Back up cleo.db")
    ap.add_argument("--full", action="store_true",
                    help="full gzipped snapshot instead of the critical slice")
    ap.add_argument("--list", action="store_true", help="list existing backups")
    args = ap.parse_args()

    if args.list:
        list_backups()
        return

    if not os.path.isfile(DB_PATH):
        print(f"ERROR: {DB_PATH} not found", file=sys.stderr)
        sys.exit(1)

    t0 = time.time()
    print(f"Backing up {DB_PATH} ({_human(os.path.getsize(DB_PATH))})")
    if args.full:
        backup_full()
    else:
        backup_critical()
    print(f"Done in {time.time() - t0:.1f}s -> {BACKUP_ROOT}")


if __name__ == "__main__":
    main()
