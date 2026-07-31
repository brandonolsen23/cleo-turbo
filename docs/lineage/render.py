import json, os, re, html
G = json.load(open("/tmp/lin/graph.json"))
OUT = "/sessions/wonderful-charming-cray/mnt/cleo-turbo/docs/cleo-app-lineage.html"

eps = {e["id"]: e for e in G["endpoints"]}
reached = set()
for p in G["pages"]:
    for c in p["calls"] + p.get("indirect_calls", []):
        reached.update(c["endpoints"])

def english(e):
    if e.get("doc"): return e["doc"]
    verb = {"GET":"Reads","POST":"Creates or runs","PUT":"Replaces","PATCH":"Updates","DELETE":"Removes"}.get(e["method"],"Uses")
    what = e["path"].replace("/api/","").replace("{}","an item")
    return f"{verb} {what}."

def sql_english(e):
    if not e["tables"]:
        return "No SQL literal found in this handler — it delegates to a helper, the filesystem, or a subprocess."
    t = e["tables"]
    n = len(e["columns"])
    star = " Uses SELECT *, so every column of those tables comes back." if e["select_star"] else ""
    joins = f"Joins {len(t)} tables: {', '.join(t)}." if len(t) > 1 else f"Reads from {t[0]}."
    return f"{joins} Touches {n} column{'s' if n!=1 else ''}.{star}"

pages = []
for p in sorted(G["pages"], key=lambda x: x["page"]):
    allcalls = [dict(c, direct=True) for c in p["calls"]] + \
               [dict(c, direct=False) for c in p.get("indirect_calls", [])]
    seen, uniq = set(), []
    for c in allcalls:
        k = (c["path"], c["fn"])
        if k in seen: continue
        seen.add(k); uniq.append(c)
    epids, tbls = [], set()
    for c in uniq:
        for i in c["endpoints"]:
            if i not in epids: epids.append(i)
            tbls.update(eps[i]["tables"])
    pages.append({"page": p["page"], "file": p["file"], "lines": p["lines"],
                  "calls": uniq, "endpoints": epids, "tables": sorted(tbls)})

payload = {
  "pages": pages,
  "endpoints": {i: {**e, "english": english(e), "sql_english": sql_english(e),
                    "orphan": i not in reached} for i, e in eps.items()},
  "tables": G["tables"], "origin": G["table_origin"],
  "types": G["types"],
  "stats": {"tables": len(G["tables"]), "columns": sum(len(v) for v in G["tables"].values()),
            "endpoints": len(eps), "pages": len(G["pages"]),
            "schema_tables": sum(1 for v in G["table_origin"].values() if v[1]=="schema"),
            "migration_tables": sum(1 for v in G["table_origin"].values() if v[1]=="migration"),
            "resolved": sum(1 for e in G["endpoints"] if e["tables"]),
            "nosql": sum(1 for e in G["endpoints"] if not e["has_sql"]),
            "unresolved": sum(1 for e in G["endpoints"] if e["has_sql"] and not e["tables"]),
            "orphans": len(eps) - len(reached)},
}

CSS = open("/sessions/wonderful-charming-cray/mnt/cleo-turbo/docs/rt-extract-flow.html").read()
CSS = CSS[CSS.index("<style>")+7 : CSS.index("</style>")]

tpl = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>
<title>Cleo — App Lineage: page → API → SQL → table</title>
<style>__CSS__
  .bar2 { display:flex; align-items:center; gap:10px; padding:6px 16px;
    border-bottom:1px solid var(--gray-4); background:var(--gray-2); flex-wrap:wrap; }
  .bar2 select { font-size:12px; padding:3px 6px; border:1px solid var(--gray-6);
    border-radius:4px; background:#fff; color:var(--gray-12); max-width:320px; }
  .bar2 .stat { font-size:11px; color:var(--gray-9); }
  .bar2 .stat b { color:var(--gray-12); font-weight:600; }
  .warn { color:var(--amber-11); }
  #canvas { height:calc(100vh - 76px); }
  .card-bd.scroll { max-height:none; }
  .pill { display:inline-block; font-size:8.5px; padding:0 4px; border-radius:3px;
    background:var(--gray-3); color:var(--gray-11); margin-left:4px;
    font-family:ui-monospace,Menlo,monospace; }
  .pill.get{background:#e1f0ff;color:#0d74ce}.pill.post{background:#e6f7ed;color:#208368}
  .pill.put,.pill.patch{background:#fff7c2;color:#ab6400}.pill.delete{background:#ffdbdc;color:#c62a2f}
  .pill.mig{background:#f3effc;color:#6550b9}
</style></head><body>
<div class="legend">
  <span class="lab">Wire types:</span>
  <span class="item"><span class="swatch" style="background:#6550b9"></span>Page reads endpoint</span>
  <span class="item"><span class="swatch" style="background:#0d74ce"></span>Endpoint runs SQL</span>
  <span class="item"><span class="swatch" style="background:#1a7a63"></span>SQL touches column</span>
  <span class="lab" style="color:var(--gray-8)">|</span>
  <span class="item"><span class="chip" style="background:var(--amber-2);border:1px solid var(--amber-4)"></span>No static call site / unresolved</span>
  <span class="ctrls"><button id="zo">−</button><span class="pct" id="pct">100%</span>
  <button id="zi">+</button><button id="rst">Reset</button></span>
</div>
<div class="bar2">
  <span class="stat">Page</span>
  <select id="pagesel"></select>
  <span class="stat" id="sum"></span>
  <span class="stat" style="margin-left:auto" id="glob"></span>
</div>
<div id="canvas"><div id="inner"><svg id="wires"></svg></div></div>
<div id="detail"><div class="hd"><span class="id" id="dId"></span><button id="dX">Close</button></div>
<pre id="dVal"></pre></div>
<script>
const G = __DATA__;
const TYPE_COLORS = { pass:"#b9bbc6", extract:"#6550b9", parse:"#0d74ce",
                      restructure:"#1a7a63", derive:"#107d98" };
const inner = document.getElementById("inner"), svg = document.getElementById("wires");
let CONNS=[], NODE_ANCHORS={}, FWD=new Map(), BACK=new Map();
let zoom=1, panX=16, panY=16, hovered=null, locked=null;

const esc = s => String(s);
function row(id, lbl, val, opt={}) {
  const r=document.createElement("div");
  r.className="row"+(opt.stack?" stack":"")+(opt.empty?" empty":"");
  r.dataset.fieldId=id;
  const a=document.createElement("span");a.className="dot in";
  const b=document.createElement("span");b.className="dot out";
  const L=document.createElement("span");L.className="lbl";L.textContent=lbl;
  const V=document.createElement("span");
  V.className="val"+(opt.mono?" mono":"")+(opt.empty?" em":"");
  V.textContent=val==null?"":esc(val);
  if(opt.html){V.innerHTML=opt.html;}
  r.append(a,L,V,b);
  r.addEventListener("pointerenter",()=>{hovered=id;draw();});
  r.addEventListener("pointerleave",()=>{hovered=null;draw();});
  r.addEventListener("click",e=>{e.stopPropagation();lock(id,opt.detail??val);});
  return r;
}
function card(title, sub, note, w) {
  const c=document.createElement("div");c.className="card";c.style.width=w+"px";
  const h=document.createElement("div");h.className="card-hd";
  const t=document.createElement("div");t.className="t";t.textContent=title;h.append(t);
  if(sub){const s=document.createElement("div");s.className="s";s.textContent=sub;h.append(s);}
  if(note){const n=document.createElement("div");n.className="s";n.style.fontFamily="inherit";
    n.style.marginTop="3px";n.textContent=note;h.append(n);}
  const b=document.createElement("div");b.className="card-bd";
  c.append(h,b);c._body=b;return c;
}
function node(id, label, module, desc, nin, nout) {
  const el=document.createElement("div");el.className="node";el.dataset.node=id;
  const pl=document.createElement("div");pl.className="pins l";
  for(let i=0;i<nin;i++){const p=document.createElement("span");p.className="pin";
    p.dataset.anchor=`n:${id}:in:${i}`;pl.append(p);}
  const bd=document.createElement("div");bd.className="body";
  const a=document.createElement("div");a.className="nl";a.textContent=label;
  const m=document.createElement("div");m.className="nm";m.textContent=module;
  bd.append(a,m);
  if(desc){const d=document.createElement("div");d.className="nd";d.textContent=desc;bd.append(d);}
  const pr=document.createElement("div");pr.className="pins r";
  for(let i=0;i<nout;i++){const p=document.createElement("span");p.className="pin";
    p.dataset.anchor=`n:${id}:out:${i}`;pr.append(p);}
  el.append(pl,bd,pr);
  el.addEventListener("pointerenter",()=>{hovered=`n:${id}:in:0`;draw();});
  el.addEventListener("pointerleave",()=>{hovered=null;draw();});
  el.addEventListener("click",e=>{e.stopPropagation();lock(`n:${id}:in:0`,desc||label);});
  return el;
}

function build(pageName) {
  inner.innerHTML=""; inner.append(svg);
  CONNS=[]; NODE_ANCHORS={};
  const pg = G.pages.find(p=>p.page===pageName);
  const lane=[]; // {id,label,module,desc,ins,outs}

  // ---- col 1: the page ----
  const c1=document.createElement("div");c1.className="col";
  const pc=card(pg.page+".tsx", pg.file, `${pg.lines} lines · ${pg.calls.length} API call sites · ${pg.endpoints.length} endpoints · ${pg.tables.length} tables`, 330);
  pg.calls.forEach((c,i)=>{
    const id=`pg:${i}`;
    pc._body.append(row(id, c.fn+(c.type?`<${c.type}>`:""), c.path,
      {mono:true, empty:!c.endpoints.length,
       detail:{call:c.fn, type:c.type, path:c.path, resolvesTo:c.endpoints,
               direct:c.direct, via:c.via||"(in the page file)"}}));
  });
  c1.append(pc);

  // ---- lane A: the call -> endpoint ----
  pg.calls.forEach((c,i)=>{
    if(!c.endpoints.length) return;
    lane.push({id:`ca${i}`, label:c.direct?"direct call":"via component",
      module:(c.via||pg.file).split("/").pop(),
      desc:(c.direct?"Called straight from the page file. ":"Called from a component the page imports: "+(c.via||"")+". ")
        +`Hits ${c.endpoints.length} endpoint${c.endpoints.length>1?"s":""}.`,
      ins:[`pg:${i}`], outs:c.endpoints.map(e=>[`ep:${e}`,"extract"])});
  });

  // ---- col 2: endpoints ----
  const c2=document.createElement("div");c2.className="col";
  pg.endpoints.forEach(id=>{
    const e=G.endpoints[id];
    const ec=card(e.method+"  "+e.path, `${e.module}.py:${e.line}  ·  ${e.func}()`, e.english, 330);
    ec._body.append(row(`ep:${id}`,"handler", e.func+"()", {mono:true, detail:e}));
    if(e.params.length) ec._body.append(row(`ep:${id}:p`,"params", e.params.join(", "), {mono:true, detail:e.params}));
    ec._body.append(row(`ep:${id}:t`,"tables", e.tables.join(", ")||null,
      {mono:true, empty:!e.tables.length, detail:e.tables}));
    c2.append(ec);
  });

  // ---- lane B: endpoint -> SQL -> columns ----
  pg.endpoints.forEach(id=>{
    const e=G.endpoints[id];
    if(!e.tables.length) return;
    lane.push({id:`sq${id.replace(/\\W/g,"_")}`, label:"SQL", module:`${e.module}.py:${e.line}`,
      desc:e.sql_english,
      ins:[`ep:${id}:t`],
      outs:[...e.tables.map(t=>[`tb:${t}`,"parse"]),
            ...e.columns.map(c=>[`tb:${c}`,"restructure"])]});
  });

  // ---- col 3: tables + columns ----
  const c3=document.createElement("div");c3.className="col";
  const used=new Set();
  pg.endpoints.forEach(id=>G.endpoints[id].tables.forEach(t=>used.add(t)));
  [...used].sort().forEach(t=>{
    const org=G.origin[t]||["?","?"];
    const touched=new Set();
    pg.endpoints.forEach(id=>G.endpoints[id].columns.forEach(c=>{
      const [tt,cc]=c.split("."); if(tt===t) touched.add(cc); }));
    const tc=card(t, org[0], `${G.tables[t].length} columns · ${touched.size} touched by this page`
      +(org[1]==="migration"?"  ⚠ defined in a migration, not schema.py":""), 300);
    tc._body.append(row(`tb:${t}`,"table", t, {mono:true, detail:{table:t, definedIn:org[0], kind:org[1], columns:G.tables[t]}}));
    G.tables[t].forEach(col=>{
      tc._body.append(row(`tb:${t}.${col}`, col, touched.has(col)?"read":null,
        {mono:true, empty:!touched.has(col), detail:{column:t+"."+col, touchedByThisPage:touched.has(col)}}));
    });
    c3.append(tc);
  });

  // ---- assemble lanes ----
  const laneA=lane.filter(l=>l.id.startsWith("ca"));
  const laneB=lane.filter(l=>l.id.startsWith("sq"));

  const mk=defs=>{const L=document.createElement("div");L.className="lane";
    defs.forEach((d,i)=>{const el=node(d.id,d.label,d.module,d.desc,d.ins.length,d.outs.length);
      el.style.top=(i*90+30)+"px";L.append(el);});return L;};
  const lA=mk(laneA), lB=mk(laneB);
  inner.append(c1,lA,c2,lB,c3);

  lane.forEach(d=>{
    NODE_ANCHORS[d.id]=[...d.ins.map((_,i)=>`n:${d.id}:in:${i}`),...d.outs.map((_,i)=>`n:${d.id}:out:${i}`)];
    d.ins.forEach((f,i)=>CONNS.push({from:f,to:`n:${d.id}:in:${i}`,type:d.outs[0]?d.outs[0][1]:"pass"}));
    d.outs.forEach(([f,t],i)=>CONNS.push({from:`n:${d.id}:out:${i}`,to:f,type:t}));
  });
  FWD=new Map();BACK=new Map();
  const av=id=>id.startsWith("n:")?"nd:"+id.split(":")[1]:id;
  CONNS.forEach(c=>{const u=av(c.from),v=av(c.to);if(u===v)return;
    if(!FWD.has(u))FWD.set(u,new Set());if(!BACK.has(v))BACK.set(v,new Set());
    FWD.get(u).add(v);BACK.get(v).add(u);});
  window.__av=av;

  const ecount=pg.endpoints.length, ccount=[...used].reduce((a,t)=>a+G.tables[t].length,0);
  document.getElementById("sum").innerHTML =
    `<b>${pg.calls.length}</b> call sites → <b>${ecount}</b> endpoints → <b>${used.size}</b> tables (<b>${ccount}</b> columns)`;
  requestAnimationFrame(()=>requestAnimationFrame(()=>{layout([[laneA,lA],[laneB,lB]]);
    requestAnimationFrame(()=>{zoom=0.5;apply();draw();});}));
  window.__lanes=[[laneA,lA],[laneB,lB]];
}

function anchorEl(id,role){
  if(id.startsWith("n:"))return inner.querySelector(`[data-anchor="${id}"]`);
  const r=inner.querySelector(`[data-field-id="${CSS.escape(id)}"]`);
  return r?r.querySelector(role==="out"?".dot.out":".dot.in"):null;
}
function layout(sets){
  const ir=inner.getBoundingClientRect();
  const yOf=(id,role)=>{const el=anchorEl(id,role);if(!el)return null;
    const r=el.getBoundingClientRect();return (r.top+r.height/2-ir.top)/zoom;};
  sets.forEach(([defs,el])=>{
    const items=[];
    defs.forEach(d=>{const n=el.querySelector(`[data-node="${d.id}"]`);if(!n)return;
      const ys=[];d.ins.forEach(f=>{const y=yOf(f,"out");if(y!=null)ys.push(y);});
      d.outs.forEach(([f])=>{const y=yOf(f,"in");if(y!=null)ys.push(y);});
      items.push({el:n,h:n.offsetHeight,want:ys.length?ys.reduce((a,b)=>a+b,0)/ys.length:0});});
    items.sort((a,b)=>a.want-b.want);
    let cur=-1e9;const GAP=10;
    items.forEach(it=>{it.top=Math.max(it.want-it.h/2,cur+GAP);cur=it.top+it.h;});
    for(let i=items.length-1;i>0;i--){const it=items[i],pv=items[i-1];
      const ideal=it.want-it.h/2;if(it.top>ideal)it.top=Math.max(ideal,pv.top+pv.h+GAP);}
    items.forEach(it=>it.el.style.top=it.top+"px");
  });
}
function walk(s,m){const seen=new Set([s]),q=[s];
  while(q.length){const c=q.pop();for(const n of (m.get(c)||[]))if(!seen.has(n)){seen.add(n);q.push(n);}}
  return seen;}
function chain(){const sa=locked||hovered;if(!sa)return null;
  const s=window.__av(sa),up=walk(s,BACK),dn=walk(s,FWD),all=new Set([...up,...dn]);
  return {has:v=>all.has(v),edge:(u,v)=>(up.has(u)&&up.has(v))||(dn.has(u)&&dn.has(v))};}
function draw(){
  const ir=inner.getBoundingClientRect();
  svg.setAttribute("width",inner.scrollWidth);svg.setAttribute("height",inner.scrollHeight);
  const ch=chain();let out="";
  for(const c of CONNS){
    const a=anchorEl(c.from,"out"),b=anchorEl(c.to,"in");if(!a||!b)continue;
    const ra=a.getBoundingClientRect(),rb=b.getBoundingClientRect();
    const x1=(ra.left+ra.width/2-ir.left)/zoom,y1=(ra.top+ra.height/2-ir.top)/zoom;
    const x2=(rb.left+rb.width/2-ir.left)/zoom,y2=(rb.top+rb.height/2-ir.top)/zoom;
    const dx=(x2-x1)*0.4;
    const hot=ch&&ch.edge(window.__av(c.from),window.__av(c.to));const dim=ch&&!hot;
    out+=`<path d="M ${x1} ${y1} C ${x1+dx} ${y1}, ${x2-dx} ${y2}, ${x2} ${y2}" fill="none" stroke="${TYPE_COLORS[c.type]||"#b9bbc6"}" stroke-width="${hot?2.5:1.1}" stroke-opacity="${dim?0.06:hot?1:0.3}" ${c.type==="pass"?'stroke-dasharray="4 3"':""} />`;
  }
  svg.innerHTML=out;
  inner.querySelectorAll(".row").forEach(r=>{
    const on=!ch||ch.has(r.dataset.fieldId);
    r.classList.toggle("dim",!on);r.classList.toggle("locked",locked===r.dataset.fieldId);});
  inner.querySelectorAll(".node").forEach(n=>{
    const on=!ch||ch.has("nd:"+n.dataset.node);n.classList.toggle("dim",!on);
    n.classList.toggle("locked",locked!=null&&(NODE_ANCHORS[n.dataset.node]||[]).includes(locked));});
}
function lock(id,v){
  if(locked===id){locked=null;document.getElementById("detail").style.display="none";}
  else{locked=id;document.getElementById("dId").textContent=id;
    document.getElementById("dVal").textContent=typeof v==="string"?(v||"(empty)"):JSON.stringify(v,null,2);
    document.getElementById("detail").style.display="block";}
  draw();}
document.getElementById("dX").onclick=()=>{locked=null;
  document.getElementById("detail").style.display="none";draw();};

const canvas=document.getElementById("canvas");
function apply(){inner.style.transform=`translate(${panX}px, ${panY}px) scale(${zoom})`;
  document.getElementById("pct").textContent=Math.round(zoom*100)+"%";}
function zoomAt(f,cx,cy){const nz=Math.min(2.5,Math.max(0.05,zoom*f)),k=nz/zoom;
  panX=cx-(cx-panX)*k;panY=cy-(cy-panY)*k;zoom=nz;apply();draw();}
canvas.addEventListener("wheel",e=>{e.preventDefault();const r=canvas.getBoundingClientRect();
  if(e.ctrlKey||e.metaKey)zoomAt(e.deltaY<0?1.12:1/1.12,e.clientX-r.left,e.clientY-r.top);
  else{panX-=e.deltaX;panY-=e.deltaY;apply();}},{passive:false});
let drag=null;
canvas.addEventListener("pointerdown",e=>{if(e.target.closest(".row")||e.target.closest(".node"))return;
  drag={x:e.clientX,y:e.clientY,ox:panX,oy:panY};canvas.classList.add("grabbing");
  canvas.setPointerCapture(e.pointerId);});
canvas.addEventListener("pointermove",e=>{if(!drag)return;
  panX=drag.ox+(e.clientX-drag.x);panY=drag.oy+(e.clientY-drag.y);apply();});
["pointerup","pointerleave"].forEach(ev=>canvas.addEventListener(ev,()=>{drag=null;canvas.classList.remove("grabbing");}));
document.getElementById("zi").onclick=()=>zoomAt(1.2,400,260);
document.getElementById("zo").onclick=()=>zoomAt(1/1.2,400,260);
document.getElementById("rst").onclick=()=>{zoom=0.5;panX=16;panY=16;apply();draw();};

const sel=document.getElementById("pagesel");
G.pages.forEach(p=>{const o=document.createElement("option");o.value=p.page;
  o.textContent=`${p.page}  (${p.endpoints.length} endpoints, ${p.tables.length} tables)`;sel.append(o);});
sel.value = G.pages.find(p=>p.page==="PropertyDetailPage") ? "PropertyDetailPage" : G.pages[0].page;
sel.onchange=()=>{locked=null;document.getElementById("detail").style.display="none";
  panX=16;panY=16;build(sel.value);};
const S=G.stats;
document.getElementById("glob").innerHTML =
  `<b>${S.pages}</b> pages · <b>${S.endpoints}</b> endpoints (<b>${S.resolved}</b> SQL-resolved, `+
  `<span class="warn">${S.nosql} no SQL, ${S.unresolved} unresolved, ${S.orphans} with no UI call site</span>) · `+
  `<b>${S.tables}</b> tables (<b>${S.schema_tables}</b> schema.py, <span class="warn">${S.migration_tables} migrations only</span>) · <b>${S.columns}</b> columns`;
build(sel.value);
window.addEventListener("resize",()=>{if(window.__lanes)layout(window.__lanes);draw();});
</script></body></html>"""

open(OUT,"w").write(tpl.replace("__CSS__", CSS).replace("__DATA__", json.dumps(payload)))
print("wrote", OUT, os.path.getsize(OUT)//1024, "KB")
