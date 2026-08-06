"""Machine-generated DB introspection. Regenerate, never hand-edit the output.

    .venv/bin/python scripts/audit/introspect_db.py
"""
import json, os, sqlite3, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DB   = os.path.join(ROOT, "data", "cleo.db")
OUT  = os.path.join(ROOT, "docs", "audit", "db_introspection.json")


def main():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    tables = [r[0] for r in c.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    out = {}
    for t in tables:
        try:
            n = c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        except Exception as e:
            out[t] = {"error": str(e)}
            continue
        cols = []
        for r in c.execute(f'PRAGMA table_info("{t}")'):
            col = r[1]
            info = {"name": col, "type": r[2], "notnull": r[3],
                    "default": r[4], "pk": r[5],
                    "rows": n, "filled": 0, "distinct": 0, "sample": None}
            if n:
                try:
                    q = c.execute(
                        f'SELECT COUNT("{col}"), COUNT(DISTINCT "{col}") FROM "{t}" '
                        f'WHERE "{col}" IS NOT NULL AND "{col}" != \'\''
                    ).fetchone()
                    info["filled"], info["distinct"] = q[0], q[1]
                    s = c.execute(
                        f'SELECT "{col}" FROM "{t}" WHERE "{col}" IS NOT NULL '
                        f'AND "{col}" != \'\' LIMIT 1').fetchone()
                    if s is not None:
                        info["sample"] = str(s[0])[:120]
                except Exception as e:
                    info["error"] = str(e)
            info["fill_pct"] = round(100.0 * info["filled"] / n, 2) if n else 0.0
            cols.append(info)
        idx = [r[1] for r in c.execute(f'PRAGMA index_list("{t}")')]
        out[t] = {"rows": n, "columns": cols, "indexes": idx}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    tot_c = sum(len(v.get("columns", [])) for v in out.values())
    empty = [t for t, v in out.items() if v.get("rows") == 0]
    dead  = [(t, col["name"]) for t, v in out.items() if v.get("rows")
             for col in v.get("columns", []) if col["filled"] == 0]
    print(f"tables {len(out)} | columns {tot_c} | empty tables {len(empty)} | "
          f"always-null columns (in non-empty tables) {len(dead)}")
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
