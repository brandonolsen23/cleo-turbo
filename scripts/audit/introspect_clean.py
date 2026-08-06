"""Machine-generated clean-data field-contract introspection.

Walks every clean-data source and emits the full field tree with fill rates,
types and a sample. This is the FACT CONTRACT as it actually exists on disk,
not as documented.

    .venv/bin/python scripts/audit/introspect_clean.py [--limit N]
"""
import glob, json, os, sys
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT  = os.path.join(ROOT, "docs", "audit", "clean_contract.json")

SOURCES = {
    "rt":            "clean-data/rt/*.json",
    "gw":            "clean-data/gw/*.json",
    "osm":           "clean-data/osm/*.json",
    "parcels":       "clean-data/parcels/*.json",
    "geocodes":      "clean-data/geocodes/*.json",
    "gw_parcel_links": "clean-data/gw-parcel-links/*.json",
    "rt_determination": "determination/rt/*.json",
    "rt_parcel_links": "engines/rt/pipeline/parcel_links/*.json",
}

MAXDEPTH = 7


def walk(node, prefix, acc, depth=0):
    if depth > MAXDEPTH:
        return
    if isinstance(node, dict):
        for k, v in node.items():
            walk(v, f"{prefix}.{k}" if prefix else k, acc, depth + 1)
    elif isinstance(node, list):
        p = f"{prefix}[]"
        a = acc[p]
        a["seen"] += 1
        a["types"].add("list")
        if node:
            a["nonempty"] += 1
            for item in node[:3]:
                walk(item, p, acc, depth + 1)
        return
    else:
        a = acc[prefix]
        a["seen"] += 1
        a["types"].add(type(node).__name__)
        if node not in (None, "", [], {}):
            a["nonempty"] += 1
            if a["sample"] is None:
                a["sample"] = str(node)[:100]
        return
    a = acc[prefix]
    a["seen"] += 1
    a["types"].add("dict" if isinstance(node, dict) else "list")
    if node:
        a["nonempty"] += 1


def main():
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    out = {}
    for name, pat in SOURCES.items():
        files = sorted(glob.glob(os.path.join(ROOT, pat)))
        files = [f for f in files if not os.path.basename(f).startswith("_")]
        if limit:
            files = files[:limit]
        acc = defaultdict(lambda: {"seen": 0, "nonempty": 0,
                                   "types": set(), "sample": None})
        n = 0
        for path in files:
            try:
                with open(path) as f:
                    d = json.load(f)
            except Exception:
                continue
            n += 1
            walk(d, "", acc, 0)
        fields = []
        for k in sorted(acc):
            a = acc[k]
            fields.append({
                "field": k,
                "present_in": a["seen"],
                "nonempty_in": a["nonempty"],
                "present_pct": round(100.0 * a["seen"] / n, 2) if n else 0,
                "fill_pct": round(100.0 * a["nonempty"] / n, 2) if n else 0,
                "types": sorted(a["types"]),
                "sample": a["sample"],
            })
        out[name] = {"records": n, "total_files": len(files), "fields": fields}
        print(f"  {name:18} {n:>7,} records  {len(fields):>4} distinct field paths")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
