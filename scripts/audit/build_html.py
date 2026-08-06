"""Render the audit as one self-contained interactive HTML page.

    .venv/bin/python scripts/audit/build_html.py
    -> docs/audit/lineage.html

No CDN, no build step. Open it in a browser.
"""
import json, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
import lineage_address as LA          # noqa: E402
import provenance_rules as R          # noqa: E402

AUD = os.path.join(ROOT, "docs", "audit")
OUT = os.path.join(AUD, "lineage.html")

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{background:#0f1115;color:#d8dee9;font:14px/1.55 -apple-system,BlinkMacSystemFont,'Segoe UI',Inter,sans-serif;padding:28px 32px 80px}
code,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px}
h1{font-size:22px;font-weight:650;letter-spacing:-.3px;margin-bottom:4px}
h2{font-size:15px;font-weight:600;margin:32px 0 12px;color:#eceff4}
.sub{color:#7b8494;font-size:13px;margin-bottom:22px}
.kpis{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:26px}
.kpi{background:#171a21;border:1px solid #242833;border-radius:9px;padding:11px 15px;min-width:118px}
.kpi .n{font-size:21px;font-weight:650;letter-spacing:-.5px}
.kpi .l{font-size:10.5px;color:#7b8494;text-transform:uppercase;letter-spacing:.6px;margin-top:2px}
.tabs{display:flex;gap:4px;border-bottom:1px solid #242833;margin-bottom:22px;flex-wrap:wrap}
.tab{padding:8px 15px;cursor:pointer;color:#7b8494;border-bottom:2px solid transparent;font-size:13px;font-weight:500}
.tab:hover{color:#d8dee9}
.tab.on{color:#eceff4;border-bottom-color:#4a9d7f}
.panel{display:none}.panel.on{display:block}
.src{fill:#4a9d7f}
.t-source{--c:#4a9d7f}.t-derived{--c:#5b8bc9}.t-determined{--c:#c9924a}.t-dead{--c:#6a7080}
.badge{display:inline-block;padding:1.5px 7px;border-radius:20px;font-size:10px;font-weight:600;
 text-transform:uppercase;letter-spacing:.5px;background:color-mix(in srgb,var(--c) 18%,transparent);
 color:var(--c);border:1px solid color-mix(in srgb,var(--c) 35%,transparent)}
.legend{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:18px;font-size:12px;color:#7b8494}
.legend b{color:var(--c)}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:22px}
@media(max-width:1020px){.cols{grid-template-columns:1fr}}
.colhead{font-size:12px;font-weight:700;letter-spacing:1px;text-transform:uppercase;color:#7b8494;
 padding-bottom:8px;border-bottom:1px solid #242833;margin-bottom:14px}
.hop{border-left:2px solid var(--c);padding:0 0 18px 15px;margin-left:5px;position:relative}
.hop::before{content:'';position:absolute;left:-5.5px;top:5px;width:9px;height:9px;border-radius:50%;
 background:var(--c);box-shadow:0 0 0 3px #0f1115}
.hop .stg{font-size:9.5px;text-transform:uppercase;letter-spacing:.9px;color:#6a7080;font-weight:600}
.hop .ttl{font-weight:600;color:#eceff4;margin:2px 0 3px;font-size:13.5px}
.hop .mod{font-size:11px;color:#5b8bc9;font-family:ui-monospace,Menlo,monospace;margin-bottom:7px;word-break:break-all}
.hop .out{background:#141821;border:1px solid #212633;border-radius:6px;padding:7px 9px;margin-bottom:7px}
.hop .out div{font:11.5px/1.6 ui-monospace,Menlo,monospace;color:#9aa4b4;word-break:break-all}
.dec{background:rgba(201,146,74,.07);border:1px solid rgba(201,146,74,.24);border-radius:6px;
 padding:7px 9px;margin-bottom:7px}
.dec .dh{font-size:9.5px;text-transform:uppercase;letter-spacing:.8px;color:#c9924a;font-weight:700;margin-bottom:4px}
.dec ul{margin:0;padding-left:15px}
.dec li{font-size:12px;color:#c3cbd8;margin-bottom:3px}
.dec li span{color:#7b8494;font-family:ui-monospace,Menlo,monospace;font-size:10.5px}
.note{font-size:12px;color:#8b94a4;border-left:2px solid #2a2f3d;padding-left:9px}
.note b{color:#d08770}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th{text-align:left;padding:8px 9px;background:#171a21;color:#7b8494;font-size:10.5px;
 text-transform:uppercase;letter-spacing:.6px;font-weight:600;position:sticky;top:0;cursor:pointer}
th:hover{color:#d8dee9}
td{padding:7px 9px;border-bottom:1px solid #1c2028;vertical-align:top}
tr:hover td{background:#141821}
.num{text-align:right;font-family:ui-monospace,Menlo,monospace}
.filt{margin-bottom:12px;display:flex;gap:7px;flex-wrap:wrap;align-items:center}
.filt input{background:#171a21;border:1px solid #242833;color:#d8dee9;padding:7px 11px;
 border-radius:6px;font-size:13px;width:260px;outline:none}
.filt input:focus{border-color:#4a9d7f}
.chip{padding:4px 11px;border-radius:20px;border:1px solid #242833;background:#171a21;
 cursor:pointer;font-size:11.5px;color:#7b8494;user-select:none}
.chip.on{background:#1e2530;color:#eceff4;border-color:#3a4150}
.no{color:#bf616a;font-weight:700}.yes{color:#4a9d7f}
.sev-high{color:#bf616a;font-weight:600}.sev-medium{color:#d08770}.sev-low{color:#7b8494}
.bar{height:5px;border-radius:3px;background:#1c2028;overflow:hidden;margin-top:5px;display:flex}
.bar i{display:block;height:100%}
.gates{display:grid;grid-template-columns:repeat(6,1fr);gap:7px;margin:14px 0 26px}
@media(max-width:1020px){.gates{grid-template-columns:repeat(2,1fr)}}
.gate{background:#171a21;border:1px solid #242833;border-radius:8px;padding:10px 11px}
.gate .gn{font-size:10px;letter-spacing:.9px;text-transform:uppercase;color:#6a7080;font-weight:700}
.gate .gt{font-weight:600;color:#eceff4;margin:3px 0 4px;font-size:13px}
.gate .gd{font-size:11.5px;color:#7b8494;line-height:1.45}
"""

JS = """
function tab(n){document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('on',t.dataset.t===n));
document.querySelectorAll('.panel').forEach(p=>p.classList.toggle('on',p.id==='p-'+n));}
function filt(tid,q,tier){const t=document.getElementById(tid);
 [...t.tBodies[0].rows].forEach(r=>{const okq=!q||r.innerText.toLowerCase().includes(q.toLowerCase());
 const okt=!tier||r.dataset.tier===tier;r.style.display=(okq&&okt)?'':'none';});}
function wire(tid,inp){const q=()=>document.getElementById(inp).value;
 let tier='';document.getElementById(inp).oninput=()=>filt(tid,q(),tier);
 document.querySelectorAll('[data-chip="'+tid+'"]').forEach(c=>c.onclick=()=>{
  const was=c.classList.contains('on');
  document.querySelectorAll('[data-chip="'+tid+'"]').forEach(x=>x.classList.remove('on'));
  if(!was){c.classList.add('on');tier=c.dataset.tier;}else{tier='';}
  filt(tid,q(),tier);});}
function sortT(tid,i,num){const t=document.getElementById(tid),b=t.tBodies[0];
 const rows=[...b.rows];const dir=t.dataset.sd==i+''?-1:1;t.dataset.sd=dir==1?i:'';
 rows.sort((a,c)=>{let x=a.cells[i].innerText,y=c.cells[i].innerText;
  if(num){x=parseFloat(x.replace(/[^0-9.-]/g,''))||0;y=parseFloat(y.replace(/[^0-9.-]/g,''))||0;return (x-y)*dir;}
  return x.localeCompare(y)*dir;});rows.forEach(r=>b.appendChild(r));}
"""


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def hop_html(h):
    p = [f'<div class="hop t-{h["tier"]}">',
         f'<div class="stg">{esc(h["stage"])} · <span class="badge">{h["tier"]}</span></div>',
         f'<div class="ttl">{esc(h["title"])}</div>',
         f'<div class="mod">{esc(h["module"])}</div>']
    if h.get("out"):
        p.append('<div class="out">' +
                 "".join(f"<div>{esc(o)}</div>" for o in h["out"]) + "</div>")
    if h.get("decisions"):
        p.append('<div class="dec"><div class="dh">&#9888; chooses</div><ul>' +
                 "".join(f"<li>{esc(d)} <span>{esc(w)}</span></li>"
                         for d, w in h["decisions"]) + "</ul></div>")
    if h.get("note"):
        n = esc(h["note"])
        for k in ("BUG", "F-", "D-", "THE POSTAL CODE ONLY EXISTS HERE",
                  "NEVER", "DISCARDED", "renumbers", "RENUMBERS"):
            n = n.replace(k, f"<b>{k}</b>")
        p.append(f'<div class="note">{n}</div>')
    p.append("</div>")
    return "".join(p)


def main():
    with open(os.path.join(AUD, "classified.json")) as f:
        C = json.load(f)
    t = C["totals"]

    tier_rows = {}
    for r in C["tables"]:
        tier_rows[r["tier"]] = tier_rows.get(r["tier"], 0) + r["rows"]
    total_rows = sum(tier_rows.values())

    H = ["<!doctype html><html><head><meta charset='utf-8'>",
         "<title>Cleo Turbo &mdash; provenance &amp; lineage audit</title>",
         f"<style>{CSS}</style></head><body>"]
    A = H.append

    A("<h1>Provenance &amp; lineage audit</h1>")
    A("<div class='sub'>Every table, column and clean-data field classified "
      "<b>source</b> / <b>derived</b> / <b>determined</b> / <b>dead</b>, "
      "and one address traced end to end. "
      "Generated by <code>scripts/audit/</code> &mdash; rerun, never hand-edit.</div>")

    kpis = [(f"{t['tables']}", "tables"), (f"{t['columns']:,}", "columns"),
            (f"{total_rows:,}", "rows"), (f"{t['clean_field_paths']}", "clean fields"),
            (f"{t['determinations']}", "determinations"), (f"{t['defects']}", "defects"),
            (f"{t['empty_tables']}", "empty tables"),
            (f"{t['never_written_columns']}", "never-written cols")]
    A("<div class='kpis'>" + "".join(
        f"<div class='kpi'><div class='n'>{n}</div><div class='l'>{l}</div></div>"
        for n, l in kpis) + "</div>")

    A("<div class='legend'>")
    for k, d in [("source", "a source system stated it"),
                 ("derived", "computed by a repeatable rule &mdash; not a choice"),
                 ("determined", "we <b>chose</b>"),
                 ("dead", "nothing writes it, or nothing reads it")]:
        A(f"<span class='t-{k}'><b>&#9632; {k}</b> &mdash; {d}</span>")
    A("</div>")

    seg = "".join(
        f"<i style='width:{100*tier_rows.get(k,0)/total_rows:.2f}%;background:{c}' "
        f"title='{k}: {tier_rows.get(k,0):,} rows'></i>"
        for k, c in [("source", "#4a9d7f"), ("derived", "#5b8bc9"),
                     ("determined", "#c9924a"), ("dead", "#6a7080")])
    A(f"<div class='bar'>{seg}</div>")
    A("<div class='sub' style='margin-top:6px'>Rows by tier &mdash; " +
      " &middot; ".join(f"<span class='t-{k}'><b>{k}</b> {tier_rows.get(k,0):,}</span>"
                        for k in ("source", "derived", "determined", "dead")) +
      f". <b>{100*tier_rows.get('determined',0)/total_rows:.0f}% of every row in the "
      "database is determination-tier</b>, stored beside the facts with nothing "
      "marking it as such.</div>")

    A("<div class='tabs'>" + "".join(
        f"<div class='tab{' on' if i==0 else ''}' data-t='{k}' onclick=\"tab('{k}')\">{n}</div>"
        for i, (k, n) in enumerate([("lineage", "Address lineage"),
                                    ("dets", f"Determinations ({t['determinations']})"),
                                    ("defects", f"Defects ({t['defects']})"),
                                    ("tables", f"Tables ({t['tables']})"),
                                    ("clean", "Clean-data contract"),
                                    ("drops", "Where facts are lost")])) + "</div>")

    # ---- lineage
    A("<div class='panel on' id='p-lineage'>")
    A("<div class='gates'>" + "".join(
        f"<div class='gate'><div class='gn'>gate {i+1}</div>"
        f"<div class='gt'>{esc(n)}</div><div class='gd'>{esc(d)}</div></div>"
        for i, (k, n, d) in enumerate(R.STAGES)) + "</div>")
    A("<h2>One address, every hop</h2>")
    A("<div class='sub'>Left: RealTrack. Right: GeoWarehouse. Amber blocks are "
      "places the code <b>chooses</b> &mdash; those belong in gate 5, not gate 2.</div>")
    A("<div class='cols'>")
    A("<div><div class='colhead'>RealTrack &mdash; property + party address</div>" +
      "".join(hop_html(h) for h in LA.RT) + "</div>")
    A("<div><div class='colhead'>GeoWarehouse &mdash; three addresses + owner mailing</div>" +
      "".join(hop_html(h) for h in LA.GW) + "</div>")
    A("</div>")
    A("<h2>Reaches clean-data but never the database</h2>")
    for src, items in LA.NOT_IN_DB.items():
        A(f"<div class='note' style='margin-bottom:10px'><b>{src.upper()}</b> &mdash; " +
          ", ".join(f"<code>{esc(i)}</code>" for i in items) + "</div>")
    A("</div>")

    # ---- determinations
    A("<div class='panel' id='p-dets'>")
    A("<h2>Every place the pipeline chooses</h2>")
    A("<div class='sub'><b>Losers kept</b> is the only question that matters for "
      "auditability: if we change our mind, can we?</div>")
    A("<div class='filt'><input id='q-dets' placeholder='filter determinations...'></div>")
    A("<table id='t-dets'><thead><tr><th onclick=\"sortT('t-dets',0)\">id</th>"
      "<th onclick=\"sortT('t-dets',1)\">what</th><th>the choice</th>"
      "<th>code</th><th onclick=\"sortT('t-dets',4)\">losers kept</th></tr></thead><tbody>")
    for d in C["determinations"]:
        lk = ("<span class='yes'>yes</span>" if d["losers_kept"]
              else "<span class='no'>NO</span>")
        note = f"<div class='note' style='margin-top:5px'>{esc(d['note'])}</div>" if d.get("note") else ""
        A(f"<tr><td class='mono'>{esc(d['id'])}</td><td><b>{esc(d['what'])}</b>{note}</td>"
          f"<td>{esc(d['choice'])}</td><td class='mono'>{esc(d['where'])}</td>"
          f"<td>{lk}</td></tr>")
    A("</tbody></table></div>")

    # ---- defects
    A("<div class='panel' id='p-defects'>")
    A("<h2>Fact-layer defects</h2>")
    A("<div class='sub'>Not choices &mdash; straight losses, mislabels and broken code "
      "found while tracing. These are gate-2 bugs.</div>")
    A("<div class='filt'><input id='q-def' placeholder='filter defects...'></div>")
    A("<table id='t-def'><thead><tr><th onclick=\"sortT('t-def',0)\">id</th>"
      "<th onclick=\"sortT('t-def',1)\">sev</th><th>what</th><th>code</th></tr></thead><tbody>")
    order = {"high": 0, "medium": 1, "low": 2}
    for f in sorted(C["defects"], key=lambda x: order[x["severity"]]):
        A(f"<tr><td class='mono'>{esc(f['id'])}</td>"
          f"<td class='sev-{f['severity']}'>{f['severity']}</td>"
          f"<td><b>{esc(f['what'])}</b><div class='note' style='margin-top:5px'>"
          f"{esc(f['detail'])}</div></td><td class='mono'>{esc(f['where'])}</td></tr>")
    A("</tbody></table></div>")

    # ---- tables
    A("<div class='panel' id='p-tables'>")
    A("<h2>Every table</h2>")
    A("<div class='filt'><input id='q-tbl' placeholder='filter tables...'>" +
      "".join(f"<span class='chip' data-chip='t-tbl' data-tier='{k}'>{k}</span>"
              for k in ("source", "derived", "determined", "dead")) + "</div>")
    A("<table id='t-tbl'><thead><tr><th onclick=\"sortT('t-tbl',0)\">table</th>"
      "<th onclick=\"sortT('t-tbl',1,1)\">rows</th><th onclick=\"sortT('t-tbl',2)\">tier</th>"
      "<th onclick=\"sortT('t-tbl',3)\">gate</th><th onclick=\"sortT('t-tbl',4,1)\">cols</th>"
      "<th>never written</th><th>note</th></tr></thead><tbody>")
    o = {"determined": 0, "dead": 1, "derived": 2, "source": 3}
    for r in sorted(C["tables"], key=lambda r: (o.get(r["tier"], 9), -r["rows"])):
        nw = ", ".join(r["never_written"][:3]) + ("…" if len(r["never_written"]) > 3 else "")
        A(f"<tr data-tier='{r['tier']}' class='t-{r['tier']}'>"
          f"<td class='mono'>{esc(r['table'])}</td><td class='num'>{r['rows']:,}</td>"
          f"<td><span class='badge'>{r['tier']}</span></td><td>{esc(r['stage'])}</td>"
          f"<td class='num'>{r['n_cols']}</td><td class='mono' style='color:#6a7080'>{esc(nw) or '—'}</td>"
          f"<td style='color:#8b94a4'>{esc(r['note'])}</td></tr>")
    A("</tbody></table></div>")

    # ---- clean contract
    A("<div class='panel' id='p-clean'>")
    A("<h2>Clean-data field contract, measured on disk</h2>")
    A("<div class='sub'>What the fact layer actually emits, not what the docs claim. "
      "<code>fill %</code> is how often the field is non-empty.</div>")
    A("<div class='filt'><input id='q-cln' placeholder='filter fields... try: address, owner, legal, arn'></div>")
    A("<table id='t-cln'><thead><tr><th onclick=\"sortT('t-cln',0)\">source</th>"
      "<th onclick=\"sortT('t-cln',1)\">field path</th>"
      "<th onclick=\"sortT('t-cln',2,1)\">fill %</th><th>types</th>"
      "<th>sample</th></tr></thead><tbody>")
    for src, v in C["clean"].items():
        for f in v["fields"]:
            if f["fill_pct"] == 0 and f["present_pct"] == 0:
                continue
            A(f"<tr><td class='mono'>{esc(src)}</td><td class='mono'>{esc(f['field'])}</td>"
              f"<td class='num'>{f['fill_pct']}</td>"
              f"<td class='mono' style='color:#6a7080'>{esc('/'.join(f['types']))}</td>"
              f"<td class='mono' style='color:#7b8494'>{esc((f['sample'] or '')[:70])}</td></tr>")
    A("</tbody></table></div>")

    # ---- drops
    A("<div class='panel' id='p-drops'>")
    A("<h2>Where the fact layer loses data</h2>")
    A("<div class='sub'>Every one of these is a place a stated fact stops existing. "
      "Gate 2 is not clean until this list is.</div>")
    for src, items in C["drops"].items():
        A(f"<h2>{src.upper()}</h2><table><thead><tr><th>code</th><th>what is lost</th>"
          "</tr></thead><tbody>")
        for where, what in items:
            A(f"<tr><td class='mono' style='white-space:nowrap'>{esc(where)}</td>"
              f"<td>{esc(what)}</td></tr>")
        A("</tbody></table>")
    A("</div>")

    A(f"<script>{JS}</script>")
    A("<script>wire('t-tbl','q-tbl');"
      "document.getElementById('q-dets').oninput=e=>filt('t-dets',e.target.value,'');"
      "document.getElementById('q-def').oninput=e=>filt('t-def',e.target.value,'');"
      "document.getElementById('q-cln').oninput=e=>filt('t-cln',e.target.value,'');"
      "</script></body></html>")

    with open(OUT, "w") as f:
        f.write("".join(H))
    print(f"-> {OUT}  ({os.path.getsize(OUT)//1024} KB)")


if __name__ == "__main__":
    main()
