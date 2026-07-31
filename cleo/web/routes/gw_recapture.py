"""
GW recapture queue API — serves engines/gw/capture_audit results.

GET  /api/gw-recapture       -> audit JSON (summary + per-PIN queue)
POST /api/gw-recapture/scan  -> re-run the scan (sync; ~30-60s over ~1.6k files)

The queue drives the Build page's Recapture tab: Brandon opens each PIN in
GeoWarehouse (deep link), extension v1.3.0 captures it clean, the watcher
ingests it, and the next scan drops the PIN from the queue (latest capture
per PIN wins).
"""

import json
import os
from fastapi import APIRouter, Depends, HTTPException

from ...web.deps import get_db, get_current_user
from engines.gw.capture_audit import scan, OUT_PATH

router = APIRouter()


@router.get("")
def get_queue(db=Depends(get_db), user=Depends(get_current_user)):
    if not os.path.isfile(OUT_PATH):
        return {"summary": None, "generated_at": None, "queue": []}
    try:
        return json.load(open(OUT_PATH, encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(500, f"Audit file unreadable: {e}")


@router.post("/scan")
def rescan(db=Depends(get_db), user=Depends(get_current_user)):
    return scan()
