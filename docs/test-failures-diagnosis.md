# Why 62 Tests Are Red

Diagnosed 2026-08-05. **Read-only investigation. Nothing changed.**

Short version: **none of the 62 failures is a logic bug.** Every one is a
missing table or column in a test's own hand-written schema. The application
code is fine; the test fixtures have drifted behind it.

There is a second, unrelated finding underneath — see §3. That one matters more.

---

## 1. The 62 failures

| test file | count | error |
|---|---|---|
| `test_discovery_v2_stems.py` | 12 | `no such table: brand_bigram_summary` |
| `test_consolidation_infrastructure.py` | 11 | `fixture 'name' not found` |
| `test_routes_activities_phase1.py` | 10 | `no such table: contact_field_overrides` |
| `test_discovery_v2_seeding.py` | 9 | missing discovery tables |
| `test_discovery_v2_expansion.py` | 9 | missing discovery tables |
| `test_discovery_v2_anchor_scores.py` | 8 | missing discovery tables |
| `test_routes_contacts_tenures.py` | 5 | `no such table: properties` |
| `test_routes_engage_synthetic_activity.py` | 4 | `no such column: current_auto_group_id` |
| `test_discovery_v2_auto_groups.py` | 3 | missing discovery tables |
| `test_routes_attribution.py` | 1 | `no such table: legacy_to_auto_group_map` |
| `test_discovery_v2_brand_index_with_signals.py` | 1 | missing discovery tables |

Every table and column named above **exists in the live database** and the app
uses them normally. Verified:

```
brand_bigram_summary            yes
contact_field_overrides         yes
legacy_to_auto_group_map        yes
properties                      yes
contacts.current_auto_group_id  yes
```

## 2. Root cause: tests carry a duplicated schema snapshot

22 test files build their own in-memory database with an inline
`conn.executescript("CREATE TABLE ...")`, and `tests/conftest.py` declares 16
more tables the same way. For example `test_discovery_v2_stems.py`:

```python
def _make_db():
    conn = sqlite3.connect(':memory:')
    conn.executescript("""
        CREATE TABLE party_fingerprints (...);
        CREATE TABLE brand_token_summary (...);
        CREATE TABLE brand_stem (...);
    """)
```

That DDL was correct when the test was written. `cleo/discovery_v2/stems.py`
has since evolved to query `brand_bigram_summary`, which the fixture never
creates. The test fails on a table the production code legitimately needs.

So the failures are a **staleness signal, not a correctness signal**. They say
"a fixture is out of date", not "the code is broken".

`test_consolidation_infrastructure.py` is a different, simpler breakage:
`fixture 'name' not found` — the test functions take a `name` argument with no
matching fixture, so all 11 error at collection.

### Why this matters anyway

Sixty-two permanently-red tests are worse than useless: they train everyone to
ignore the suite, so a *real* regression lands invisibly. Any of the work built
on top of the spine will be reviewed against a suite nobody trusts.

**Fixing them is a real change across ~23 files and needs approval — not done.**
The obvious fix is to have fixtures build from the same source as production
(`create_all_tables()` plus migrations) instead of a hand-copied snapshot, which
makes this class of drift structurally impossible.

---

## 3. The bigger finding: the database cannot be rebuilt from source

While tracing where the missing tables come from:

| | |
|---|---|
| tables in the live database | **150** |
| tables declared in `cleo/database/schema.py` | **68** |
| migration files in `cleo/database/migrations/` | **48** |

The other 82 tables are created by migrations. That is a normal pattern — but:

- `cleo/database/migrations/__init__.py` is **empty**. There is no
  `apply_all()` runner.
- `schema.py` imports exactly **one** migration by name
  (`046_org_substrate`), not the set.
- There is **no `schema_version`, `migrations`, or `applied_migrations`
  table**. Nothing records which migrations have run.
- Each migration exposes `migrate(conn)` and is evidently invoked by hand.

**Consequence:** if `data/cleo.db` were lost or corrupted, running
`create_all_tables()` would produce 68 of 150 tables. Restoring the rest means
manually running 48 migrations in the right order, with nothing tracking which
have already been applied and no guarantee they are all idempotent.

The database is gitignored, so it exists in exactly one place on one machine.

This is not urgent tonight, and it is not caused by any recent work. But it is
the sort of thing that is inexpensive to fix now and extremely expensive to
discover during an actual recovery.

Two small, low-risk steps would remove most of the exposure:

1. A `schema_version` table plus an `apply_all(conn)` runner that walks
   `migrations/` in order and records what it applied.
2. A scheduled `data/cleo.db` backup. A `.backup` copy takes seconds — the file
   is 4.6 GB, and it is currently the only copy of every stable ID
   (`PRO_`/`CON_`/`GRP_`) and every CRM table.

Point 2 is worth doing regardless of whether the migration runner ever gets
built. CRM tables — deals, notes, lists, opportunities — are user-authored and
exist nowhere else.

---

## 4. Not done, deliberately

- No test was modified.
- No fixture was modified.
- No migration was run.
- No schema was changed.

All of the above need a decision from you first.

---

## 5. Backups — done 2026-08-05

`scripts/backup_db.py`, scheduled via launchd. Two tiers, both using SQLite's
online `.backup` API (safe on a live database; a plain file copy is not).

| tier | contents | size | runtime | schedule | keeps |
|---|---|---|---|---|---|
| critical | 37 irreplaceable tables, 508,665 rows | 50 MB | 1.5 s | daily 02:00 | 14 |
| full | whole database, gzipped | 5 GB → 1000 MB | 58 s | Sunday 03:00 | 2 |

Destination: `~/Backups/cleo-turbo/`. Logs in `logs/`.

The critical tier is the one that matters. It holds `id_mappings` (466,317
stable PRO_/CON_/GRP_ ids), `app_meta` (the id counters), every CRM table, and
the hand-curated labeling verdicts. Everything else in the 5 GB file is derived
and can be rebuilt from `clean-data/` in a couple of minutes.

Restore verified, not assumed: `PRAGMA integrity_check` returns ok, 38 tables
present, and `id_mappings` matches the live database at 466,317 rows.

    python scripts/backup_db.py            # critical, manual
    python scripts/backup_db.py --full     # full snapshot, manual
    python scripts/backup_db.py --list     # what exists
    launchctl list | grep cleoturbo        # confirm both jobs are loaded

### Still local-only

Both tiers write to the same physical disk as the database. That covers
corruption, a bad migration, and accidental deletion — not drive failure or
loss of the machine. The 50 MB critical file is small enough to sync
off-machine; where it should go is your call, so it has not been wired up.
