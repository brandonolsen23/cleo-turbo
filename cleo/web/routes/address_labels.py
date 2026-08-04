"""
Address-label queue API — Gate A Part 3.

GET  /api/address-labels           -> summary (line + record counts per type)
GET  /api/address-labels/{type}    -> paginated rows for one type
POST /api/address-labels/scan      -> re-run the clean-data scan

Serves engines/rt/address_label_audit.py output. Rows link to
/transactions/{source_id} in the UI. When the P3 schema work lands
(transaction_parcels), this moves to SQL; until then the audit JSON is the
store, same pattern as the GW recapture queue.
"""

import json
import os
from fastapi import APIRouter, Depends, HTTPException, Query

from ...web.deps import get_db, get_current_user
from engines.rt.address_label_audit import scan, OUT_PATH, TYPES

router = APIRouter()


def _load():
    if not os.path.isfile(OUT_PATH):
        return None
    try:
        return json.load(open(OUT_PATH, encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(500, f"Audit file unreadable: {e}")


@router.get("")
def get_summary(db=Depends(get_db), user=Depends(get_current_user)):
    data = _load()
    if data is None:
        return {"generated_at": None, "summary": {}, "record_counts": {},
                "records_scanned": 0}
    return {k: data[k] for k in
            ("generated_at", "summary", "record_counts", "records_scanned")}


@router.post("/scan")
def rescan(db=Depends(get_db), user=Depends(get_current_user)):
    p = scan()
    return {k: p[k] for k in
            ("generated_at", "summary", "record_counts", "records_scanned")}


@router.get("/{label_type}")
def get_rows(label_type: str,
             page: int = Query(1, ge=1),
             per_page: int = Query(50, ge=1, le=200),
             q: str = Query(None),
             db=Depends(get_db), user=Depends(get_current_user)):
    if label_type not in TYPES:
        raise HTTPException(400, f"Invalid type. Allowed: {list(TYPES)}")
    data = _load()
    rows = (data or {}).get("rows", {}).get(label_type, [])
    if q and q.strip():
        needle = q.strip().lower()
        rows = [r for r in rows
                if needle in r["display"].lower() or needle in r["source_id"].lower()]
    total = len(rows)
    start = (page - 1) * per_page
    return {
        "results": rows[start:start + per_page],
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": (total + per_page - 1) // per_page if total else 0,
    }
