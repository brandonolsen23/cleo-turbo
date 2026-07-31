"""
GW capture audit — builds the recapture queue (P1, property-rewire-plan).

Scans every capture in engines/gw/pipeline/html/ and flags, per PIN (latest
capture wins), the two known capture-quality defects:

- truncated_notes: the Sales History "More" toggle is present unexpanded, so
  the transferred-together PIN list is cut to 3 (extension < v1.1.0, or the
  main-world click fix < v1.3.0 silently failing).
- dialog_corrupted: a Material dialog / showing backdrop was rendered into the
  snapshot (first-login promo before extension v1.2.0).

PIN attribution comes from clean-data/gw records (source_file -> pin) when
available, falling back to a registry-section regex. Detection runs on
script-stripped markup so component names inside Angular bundles and CSS class
names inside <style> blocks don't false-positive (both verified 2026-07-31).

Output: clean-data/gw/_capture_audit.json
    { summary, generated_at, queue: [ {pin, file, version, expanded,
      truncated_notes, dialog_corrupted, mtime} ], files_scanned }

Run:  .venv/bin/python -m engines.gw.capture_audit
The API endpoint /api/gw-recapture serves the JSON; POST .../scan re-runs this.
"""

import glob
import json
import os
import re
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HTML_DIR = os.path.join(REPO, "engines", "gw", "pipeline", "html")
CLEAN_DIR = os.path.join(REPO, "clean-data", "gw")
OUT_PATH = os.path.join(CLEAN_DIR, "_capture_audit.json")

_SCRIPT_RE = re.compile(r"<script\b.*?</script>", re.S | re.I)
_STAMP_RE = re.compile(r"cleo-gw-capture v([\d.]+)(?: expanded=(\d+))?")
_TRUNC_RE = re.compile(r'id="vs-tbl-link-notes-m-or-l"[^>]*>\s*More\s*<')
_DIALOG_RE = re.compile(
    r'<mat-dialog-container|class="[^"]*cdk-overlay-backdrop-showing'
)
_PIN_RE = re.compile(r'id="reg-pin".{0,400}?(\d{9})', re.S)


def _pin_map_from_clean():
    """source_file basename -> pin, from clean-data/gw records."""
    m = {}
    for f in glob.glob(os.path.join(CLEAN_DIR, "GW*.json")):
        try:
            rec = json.load(open(f, encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        src = rec.get("source_file") or ""
        pin = rec.get("pin") or ""
        if src and pin:
            m[os.path.basename(src)] = str(pin).replace("-", "")
    return m


def scan():
    pin_by_file = _pin_map_from_clean()
    rows = []
    for f in sorted(glob.glob(os.path.join(HTML_DIR, "*.html"))):
        base = os.path.basename(f)
        try:
            s = open(f, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        stamp = _STAMP_RE.search(s)
        body = _SCRIPT_RE.sub("", s)
        pin = pin_by_file.get(base)
        if not pin:
            m = _PIN_RE.search(body)
            pin = m.group(1) if m else None
        rows.append({
            "file": base,
            "pin": pin,
            "version": stamp.group(1) if stamp else None,
            "expanded": int(stamp.group(2)) if stamp and stamp.group(2) else None,
            "truncated_notes": bool(_TRUNC_RE.search(body)),
            "dialog_corrupted": bool(_DIALOG_RE.search(body)),
            "mtime": int(os.stat(f).st_mtime),
        })

    # Latest capture per PIN decides whether the PIN needs recapture.
    by_pin = {}
    for r in rows:
        key = r["pin"] or ("UNKNOWN:" + r["file"])
        if key not in by_pin or r["mtime"] > by_pin[key]["mtime"]:
            by_pin[key] = r
    queue = sorted(
        (r for r in by_pin.values()
         if r["truncated_notes"] or r["dialog_corrupted"]),
        key=lambda r: (not r["truncated_notes"], -r["mtime"]),
    )
    summary = {
        "scanned_files": len(rows),
        "distinct_pins": len(by_pin),
        "queue_size": len(queue),
        "truncated": sum(1 for r in queue if r["truncated_notes"]),
        "dialog_corrupted": sum(1 for r in queue if r["dialog_corrupted"]),
        "unattributed_files": sum(1 for r in rows if not r["pin"]),
    }
    payload = {
        "summary": summary,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "queue": queue,
    }
    os.makedirs(CLEAN_DIR, exist_ok=True)
    json.dump(payload, open(OUT_PATH, "w"), indent=1)
    return payload


if __name__ == "__main__":
    p = scan()
    print(json.dumps(p["summary"], indent=1))
    print("wrote", OUT_PATH)
