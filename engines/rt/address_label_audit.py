"""
Address-label audit — Gate A Part 3 (approved 2026-08-04).

Scans clean-data/rt and builds the per-type index of property address lines
(street_address / legal_description / street_name_only / lot_continuation /
rural_route / unknown), so the labels the classifier already assigns become a
visible, clickable queue in the app (Data Quality page) instead of latent JSON.

"Legal-desc addresses" is the headline queue (~20.7k lines): future
legal-description parcel resolution work hangs off this label. `unknown` is
the true data-quality queue (classifier couldn't type the line).

Output: clean-data/rt/_address_label_audit.json
    { summary: {type: line_count}, record_counts: {type: n_records},
      generated_at, rows: {type: [{source_id, display, group_role}] } }

Run:  .venv/bin/python -m engines.rt.address_label_audit
API:  GET /api/address-labels (summary), GET /api/address-labels/{type},
      POST /api/address-labels/scan
"""

import glob
import json
import os
import time
from collections import Counter, defaultdict

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CLEAN = os.path.join(REPO, "clean-data", "rt")
OUT_PATH = os.path.join(CLEAN, "_address_label_audit.json")

TYPES = ("street_address", "legal_description", "street_name_only",
         "lot_continuation", "rural_route", "unknown")


def scan():
    summary = Counter()
    record_counts = Counter()
    rows = defaultdict(list)
    n_records = 0
    for f in sorted(glob.glob(os.path.join(CLEAN, "RT*.json"))):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        n_records += 1
        sid = d.get("source_id") or os.path.basename(f)[:-5]
        seen_types = set()
        for a in (d.get("property") or {}).get("addresses", []):
            t = a.get("type") or "unknown"
            summary[t] += 1
            seen_types.add(t)
            rows[t].append({
                "source_id": sid,
                "display": (a.get("display") or "")[:120],
                "group_role": a.get("group_role"),
            })
        for t in seen_types:
            record_counts[t] += 1

    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "records_scanned": n_records,
        "summary": {t: summary.get(t, 0) for t in TYPES},
        "record_counts": {t: record_counts.get(t, 0) for t in TYPES},
        "rows": {t: rows.get(t, []) for t in TYPES},
    }
    json.dump(payload, open(OUT_PATH, "w"))
    return payload


if __name__ == "__main__":
    p = scan()
    print(json.dumps({"summary": p["summary"],
                      "record_counts": p["record_counts"],
                      "records_scanned": p["records_scanned"]}, indent=1))
    print("wrote", OUT_PATH)
