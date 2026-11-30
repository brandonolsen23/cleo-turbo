#!/bin/bash
# RT daily collection: scrape new transactions, then process them through
# the pipeline (extract -> classify -> normalize -> resolve -> compile).
# Run by launchd (com.cleo.rt-daily-scraper) at 7:30am and at login.
# Both steps are idempotent; overlapping runs are prevented by the
# orchestrator's lockfile awareness.
set -uo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"
PY="$REPO/.venv/bin/python"

echo "=== rt-daily-run $(date '+%Y-%m-%d %H:%M:%S') ==="
"$PY" -m engines.rt.scraper.daily_scraper --daily
SCRAPE_RC=$?
echo "--- scraper exit: $SCRAPE_RC ---"

"$PY" engines/rt/watcher.py --once
WATCH_RC=$?
echo "--- watcher exit: $WATCH_RC ---"

# Health check: the watcher returns 0 even when the rebuild stage crashes,
# which hid an Aug-Nov 2026 outage where the derived tables sat empty.
# Fail loudly if the core tables are empty after the run.
HEALTH=$("$PY" -c "
from cleo.database.connection import get_connection
c = get_connection()
print(min(c.execute('select count(*) from properties').fetchone()[0],
          c.execute('select count(*) from transactions').fetchone()[0]))
c.close()
" 2>/dev/null)
if [ -z "$HEALTH" ] || [ "$HEALTH" -lt 1000 ]; then
  echo "!!! HEALTH CHECK FAILED: properties/transactions empty (got '${HEALTH}'). Rebuild likely crashed; see launchd.err.log ---"
  /usr/bin/osascript -e 'display notification "Cleo rebuild failed: properties are empty. Check launchd.err.log." with title "Cleo RT daily run" sound name "Basso"' >/dev/null 2>&1
  WATCH_RC=3
else
  echo "--- health check OK: min(properties, transactions) = $HEALTH ---"
fi

# Top up Government of Canada bond yields from the Bank of Canada Valet API.
# The web app only ingests these on startup, but the backend runs for weeks
# at a time, so the dashboard tile goes stale. Refreshing here guarantees a
# daily top-up regardless of backend restarts. Non-fatal: a network hiccup
# must never fail the daily run (the scraper is what matters), so this step's
# exit code is deliberately not folded into the run's exit status.
echo "--- bond yields top-up ---"
"$PY" -c "
from cleo.database.connection import get_connection
from cleo.rates.ingest import backfill_bond_yields
conn = get_connection()
try:
    n = backfill_bond_yields(conn)
    print(f'bond_yields: upserted {n} observation(s)')
except Exception as exc:
    print(f'bond_yields top-up skipped: {exc}')
finally:
    conn.close()
"

echo "=== done $(date '+%Y-%m-%d %H:%M:%S') ==="
exit $(( SCRAPE_RC > WATCH_RC ? SCRAPE_RC : WATCH_RC ))
