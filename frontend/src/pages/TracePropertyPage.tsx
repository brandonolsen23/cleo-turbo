import { useEffect, useRef, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { Text, Badge } from "@radix-ui/themes";
import { fetchApi } from "../api/client";
import TRACE from "../trace/propertyDetailTrace.json";

/**
 * Trace view: left = lineage canvas (raw RT → clean → DB → API),
 * right = the REAL Property Detail page in an iframe. Wires are drawn to the
 * actual on-screen elements, located via data-trace attributes.
 * Read-only: this page changes nothing, it only shows where values come from.
 */

const EMPTY = "__EMPTY__";
const COLORS: Record<string, string> = {
  pass: "#b9bbc6", extract: "#6550b9", parse: "#0d74ce",
  restructure: "#1a7a63", derive: "#107d98", fail: "#c62a2f",
};

type Row = { id?: string; sec?: string; lbl?: string; v?: string; path?: string; tag?: string; big?: number; mono?: number; stack?: number };
type NodeDef = { id: string; label: string; module: string; desc: string; ins: string[]; outs: [string, string][]; kind?: string; taken?: string | null; alt?: string | null };

export default function TracePropertyPage() {
  const { id } = useParams();
  const hostRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const contRef = useRef<HTMLDivElement>(null);      // iframe scale wrapper
  const ctlRef = useRef<{ zoomBy: (f: number) => void; fit: () => void }>({ zoomBy: () => {}, fit: () => {} });
  const PAGE_W = 1280;                                // logical width the app page renders at
  const [prop, setProp] = useState<Record<string, unknown> | null>(null);
  const [drift, setDrift] = useState<{ missing: string[]; untraced: string[] }>({ missing: [], untraced: [] });
  const stateRef = useRef({ zoom: 0.52, panX: 8, panY: 8, hovered: null as string | null, locked: null as string | null });

  useEffect(() => {
    if (id) fetchApi<Record<string, unknown>>(`/properties/${id}`).then(setProp).catch(() => setProp(null));
  }, [id]);

  useEffect(() => {
    if (!prop || !hostRef.current) return;
    const host = hostRef.current;
    const svg = svgRef.current!;
    const st = stateRef.current;
    host.innerHTML = "";

    const cols = (TRACE as any).cols as { title: string; sub: string; note: string; w: number; rows: Row[] }[];
    const lanes = (TRACE as any).lanes as NodeDef[][];
    const isExample = prop.most_recent_source_id !== (TRACE as any).exampleRecord;

    const val = (r: Row): string => {
      if (r.path) {
        const v = prop[r.path];
        return v === null || v === undefined || v === "" ? EMPTY : String(v);
      }
      return r.v ?? "";
    };

    // ---------- build canvas DOM ----------
    const conns: { from: string; to: string; type: string }[] = [];
    const nodeAnchors: Record<string, string[]> = {};
    const mkRow = (r: Row) => {
      const el = document.createElement("div");
      const v = val(r);
      const em = v === EMPTY;
      el.className = "tr-row" + (em ? " tr-empty" : "");
      el.dataset.fieldId = r.id!;
      el.innerHTML = `<span class="tr-dot tr-in"></span><span class="tr-lbl">${r.lbl}</span>` +
        `<span class="tr-val${r.mono ? " tr-mono" : ""}${r.big ? " tr-big" : ""}${em ? " tr-em" : ""}">${em ? "EMPTY" : v.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</span>` +
        `<span class="tr-dot tr-out"></span>`;
      el.onpointerenter = () => { st.hovered = r.id!; draw(); };
      el.onpointerleave = () => { st.hovered = null; draw(); };
      return el;
    };
    // columns 0..3 only — column 4 (screen) is the live iframe
    cols.slice(0, 4).forEach((c, ci) => {
      const card = document.createElement("div");
      card.className = "tr-card";
      card.style.width = c.w + "px";
      card.innerHTML = `<div class="tr-hd"><div class="tr-t">${c.title}</div><div class="tr-s">${c.sub}</div><div class="tr-n">${c.note}</div>` +
        (ci < 2 && isExample ? `<div class="tr-n" style="color:var(--amber-11)">values shown are from the example record; open Pipeline → Trace for this one</div>` : "") + `</div>`;
      const bd = document.createElement("div");
      c.rows.forEach((r) => { if (r.sec) { const s = document.createElement("div"); s.className = "tr-sec"; s.textContent = r.sec; bd.append(s); } else bd.append(mkRow(r)); });
      card.append(bd);
      host.append(card);
      if (lanes[ci]) {
        const lane = document.createElement("div");
        lane.className = "tr-lane";
        lanes[ci].forEach((n, i) => {
          const el = document.createElement("div");
          el.className = "tr-node" + (n.kind === "decision" ? " tr-dec" : "");
          el.dataset.node = n.id;
          el.style.top = i * 120 + 24 + "px";
          el.innerHTML =
            `<div class="tr-pins">${n.ins.map((_, j) => `<span class="tr-pin" data-anchor="n:${n.id}:in:${j}"></span>`).join("")}</div>` +
            `<div class="tr-body"><div class="tr-nl">${n.label}</div><div class="tr-nm">${n.module}</div><div class="tr-nd">${n.desc}</div>` +
            (n.taken ? `<div class="tr-br tr-taken">→ ${n.taken}</div>` : "") +
            (n.alt ? `<div class="tr-br tr-alt">not taken: ${n.alt}</div>` : "") + `</div>` +
            `<div class="tr-pins">${n.outs.map((_, j) => `<span class="tr-pin" data-anchor="n:${n.id}:out:${j}"></span>`).join("")}</div>`;
          el.onpointerenter = () => { st.hovered = `n:${n.id}:in:0`; draw(); };
          el.onpointerleave = () => { st.hovered = null; draw(); };
          lane.append(el);
          nodeAnchors[n.id] = [...n.ins.map((_, j) => `n:${n.id}:in:${j}`), ...n.outs.map((_, j) => `n:${n.id}:out:${j}`)];
          n.ins.forEach((f, j) => conns.push({ from: f, to: `n:${n.id}:in:${j}`, type: n.outs[0]?.[1] ?? "pass" }));
          n.outs.forEach(([f, t], j) => conns.push({ from: `n:${n.id}:out:${j}`, to: f, type: t }));
        });
        host.append(lane);
      }
    });

    // ---------- directed graph for hover chains ----------
    const screenTag: Record<string, string> = {};
    cols[4].rows.forEach((r) => { if (r.id && r.tag) screenTag[r.id] = r.tag; });
    const av = (x: string) => (x.startsWith("n:") ? "nd:" + x.split(":")[1] : x);
    const FWD = new Map<string, Set<string>>(), BACK = new Map<string, Set<string>>();
    conns.forEach((c) => {
      const u = av(c.from), v = av(c.to);
      if (u === v) return;
      if (!FWD.has(u)) FWD.set(u, new Set());
      if (!BACK.has(v)) BACK.set(v, new Set());
      FWD.get(u)!.add(v); BACK.get(v)!.add(u);
    });
    const walk = (s: string, m: Map<string, Set<string>>) => {
      const seen = new Set([s]); const q = [s];
      while (q.length) { const c = q.pop()!; for (const n of m.get(c) ?? []) if (!seen.has(n)) { seen.add(n); q.push(n); } }
      return seen;
    };

    // ---------- iframe element lookup ----------
    const tagEls = (): Record<string, HTMLElement> => {
      const doc = iframeRef.current?.contentDocument;
      const out: Record<string, HTMLElement> = {};
      if (!doc) return out;
      doc.querySelectorAll<HTMLElement>("[data-trace]").forEach((el) => { out[el.dataset.trace!] = el; });
      return out;
    };

    const apply = () => { host.style.transform = `translate(${st.panX}px, ${st.panY}px) scale(${st.zoom})`; };

    function draw() {
      const wrap = host.parentElement!.getBoundingClientRect();
      svg.setAttribute("width", String(wrap.width)); svg.setAttribute("height", String(wrap.height));
      const seed = st.locked || st.hovered;
      let chain: { has: (v: string) => boolean; edge: (a: string, b: string) => boolean } | null = null;
      if (seed) {
        const s = av(seed), up = walk(s, BACK), dn = walk(s, FWD);
        const all = new Set([...up, ...dn]);
        chain = { has: (v) => all.has(v), edge: (a, b) => (up.has(a) && up.has(b)) || (dn.has(a) && dn.has(b)) };
      }
      const anchor = (fid: string, role: "in" | "out"): DOMRect | null => {
        if (fid.startsWith("n:")) return host.querySelector(`[data-anchor="${fid}"]`)?.getBoundingClientRect() ?? null;
        const row = host.querySelector(`[data-field-id="${CSS.escape(fid)}"]`);
        return row?.querySelector(role === "out" ? ".tr-out" : ".tr-in")?.getBoundingClientRect() ?? null;
      };
      const els = tagEls();
      const cb = contRef.current!.getBoundingClientRect();
      const k = cb.width / PAGE_W;                    // iframe display scale
      let paths = "";
      const wire = (a: DOMRect, x2: number, y2: number, type: string, hot: boolean, dim: boolean) => {
        const x1 = a.left + a.width / 2 - wrap.left, y1 = a.top + a.height / 2 - wrap.top;
        const dx = (x2 - x1) * 0.4;
        paths += `<path d="M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}" fill="none" stroke="${COLORS[type] || "#b9bbc6"}" stroke-width="${hot ? 2.6 : 1.2}" stroke-opacity="${dim ? 0.05 : hot ? 1 : 0.3}" ${type === "pass" ? 'stroke-dasharray="4 3"' : type === "fail" ? 'stroke-dasharray="2 4"' : ""}/>`;
      };
      for (const c of conns) {
        const sEnd = screenTag[c.to];   // wire terminating on the live page
        const a = anchor(c.from, "out");
        if (!a) continue;
        const hot = chain ? chain.edge(av(c.from), av(c.to)) : false;
        const dim = chain ? !hot : false;
        if (sEnd) {
          const el = els[sEnd];
          if (!el) continue;
          const r = el.getBoundingClientRect();           // iframe-logical coords
          const yRaw = cb.top + (r.top + r.height / 2) * k - wrap.top;
          const y = Math.min(Math.max(yRaw, cb.top - wrap.top + 4), cb.bottom - wrap.top - 4);
          wire(a, cb.left - wrap.left + 2, y, c.type, hot, dim);
          if (hot) { el.style.outline = "2px solid var(--jade-9)"; el.style.outlineOffset = "2px"; }
          else { el.style.outline = ""; }
        } else {
          const b = anchor(c.to, "in");
          if (!b) continue;
          wire(a, b.left + b.width / 2 - wrap.left, b.top + b.height / 2 - wrap.top, c.type, hot, dim);
        }
      }
      svg.innerHTML = paths;
      host.querySelectorAll<HTMLElement>(".tr-row").forEach((r) => r.classList.toggle("tr-dim", !!chain && !chain.has(r.dataset.fieldId!)));
      host.querySelectorAll<HTMLElement>(".tr-node").forEach((n) => n.classList.toggle("tr-dim", !!chain && !chain.has("nd:" + n.dataset.node)));
    }

    // hover from inside the real page
    const wireIframe = () => {
      // scale the embedded page: renders at PAGE_W, displayed shrunk to fit its pane
      const cb = contRef.current!.getBoundingClientRect();
      const k = cb.width / PAGE_W;
      const f = iframeRef.current!;
      f.style.width = PAGE_W + "px";
      f.style.height = cb.height / k + "px";
      f.style.transform = `scale(${k})`;
      f.style.transformOrigin = "0 0";
      const els = tagEls();
      const tag2row: Record<string, string> = {};
      cols[4].rows.forEach((r) => { if (r.tag && r.id) tag2row[r.tag] = r.id; });
      Object.entries(els).forEach(([tag, el]) => {
        el.style.cursor = "help";
        el.onmouseenter = () => { st.hovered = tag2row[tag] ?? null; draw(); };
        el.onmouseleave = () => { st.hovered = null; draw(); };
      });
      // drift check — both directions
      const wanted = cols[4].rows.filter((r) => r.tag).map((r) => r.tag!);
      const missing = [...new Set(wanted.filter((t) => !els[t]))];
      const untraced = Object.keys(els).filter((t) => !wanted.includes(t));
      setDrift({ missing, untraced });
      iframeRef.current?.contentWindow?.addEventListener("scroll", draw, { passive: true });
      draw();
    };
    const ifr = iframeRef.current!;
    if (ifr.contentDocument?.readyState === "complete" && ifr.contentDocument.querySelector("[data-trace]")) wireIframe();
    ifr.onload = () => setTimeout(wireIframe, 800);   // let the inner page fetch + render
    const t1 = setTimeout(wireIframe, 2500);          // belt and braces for HMR/loads

    // pan / zoom
    const wrapEl = host.parentElement!;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      if (e.ctrlKey || e.metaKey) {
        const r = wrapEl.getBoundingClientRect();
        const cx = e.clientX - r.left, cy = e.clientY - r.top;
        const nz = Math.min(2, Math.max(0.1, st.zoom * (e.deltaY < 0 ? 1.1 : 1 / 1.1)));
        const k = nz / st.zoom;
        st.panX = cx - (cx - st.panX) * k; st.panY = cy - (cy - st.panY) * k; st.zoom = nz;
      } else { st.panX -= e.deltaX; st.panY -= e.deltaY; }
      apply(); draw();
    };
    wrapEl.addEventListener("wheel", onWheel, { passive: false });
    const fit = () => {
      const paneW = wrapEl.getBoundingClientRect().width;
      st.zoom = Math.min(0.9, Math.max(0.18, (paneW - 24) / (host.scrollWidth || 1)));
      st.panX = 8; st.panY = 8; apply(); draw();
    };
    ctlRef.current = {
      zoomBy: (f: number) => {
        const r = wrapEl.getBoundingClientRect();
        const cx = r.width / 2, cy = r.height / 2;
        const nz = Math.min(2, Math.max(0.1, st.zoom * f));
        const kk = nz / st.zoom;
        st.panX = cx - (cx - st.panX) * kk; st.panY = cy - (cy - st.panY) * kk; st.zoom = nz;
        apply(); draw();
      },
      fit,
    };
    // readable default: start at 55% on the first two column groups, not fit-to-soup
    requestAnimationFrame(() => requestAnimationFrame(() => {
      st.zoom = 0.55; st.panX = 8; st.panY = 8; apply(); draw();
    }));
    return () => { clearTimeout(t1); wrapEl.removeEventListener("wheel", onWheel); };
  }, [prop]);

  return (
    <div className="flex flex-col" style={{ height: "calc(100vh - 56px)" }}>
      <style>{`
        .tr-card{border:1px solid var(--gray-6);border-radius:8px;background:white;flex-shrink:0}
        .tr-hd{padding:8px 12px;border-bottom:1px solid var(--gray-4);background:var(--gray-2);border-radius:8px 8px 0 0}
        .tr-t{font-size:13px;font-weight:500}.tr-s{font-size:10px;font-family:monospace;color:var(--gray-9)}
        .tr-n{font-size:10px;color:var(--gray-9);margin-top:2px}
        .tr-sec{font-size:9px;text-transform:uppercase;letter-spacing:.04em;color:var(--gray-9);padding:6px 12px 2px}
        .tr-row{position:relative;display:flex;gap:8px;padding:2.5px 12px;align-items:flex-start}
        .tr-row.tr-empty{background:var(--amber-2)}
        .tr-lbl{font-size:10.5px;font-family:monospace;color:var(--gray-11);flex-shrink:0}
        .tr-val{font-size:10.5px;margin-left:auto;text-align:right;white-space:pre-wrap;word-break:break-word}
        .tr-val.tr-mono{font-family:monospace;font-size:9.5px;color:var(--gray-11)}
        .tr-val.tr-big{font-size:12.5px;font-weight:600;color:var(--jade-11)}
        .tr-val.tr-em{color:var(--amber-11);font-style:italic}
        .tr-dot{position:absolute;top:7px;width:7px;height:7px;border-radius:50%;background:var(--gray-8)}
        .tr-in{left:-3.5px}.tr-out{right:-3.5px}
        .tr-lane{position:relative;width:250px;flex-shrink:0;align-self:stretch}
        .tr-node{position:absolute;left:0;right:0;display:flex;border:1px solid var(--jade-6);background:var(--jade-2);border-radius:6px}
        .tr-node.tr-dec{border-color:#e5a000;background:#fffbeb}
        .tr-pins{display:flex;flex-direction:column;justify-content:space-around;padding:4px 0}
        .tr-pins:first-child{margin-left:-4px}.tr-pins:last-child{margin-right:-4px}
        .tr-pin{width:7px;height:7px;border-radius:50%;background:var(--jade-9)}
        .tr-dec .tr-pin{background:#e5a000}
        .tr-body{flex:1;padding:5px 7px}
        .tr-nl{font-size:10px;font-weight:600;color:var(--jade-11);text-align:center}
        .tr-dec .tr-nl{color:#ab6400}
        .tr-nm{font-size:8.5px;font-family:monospace;color:var(--gray-9);text-align:center}
        .tr-nd{font-size:9px;line-height:1.35;color:var(--gray-11);margin-top:4px;border-top:1px solid var(--jade-6);padding-top:4px}
        .tr-br{font-size:9px;margin-top:4px;padding:3px 5px;border-radius:3px}
        .tr-taken{background:#e6f7ed;color:#208368;border:1px solid #acdec8}
        .tr-alt{background:var(--gray-3);color:var(--gray-9);border:1px dashed var(--gray-7)}
        .tr-dim{opacity:.15}
      `}</style>
      <div className="flex items-center gap-3 px-4 py-2 border-b" style={{ borderColor: "var(--gray-4)", background: "var(--gray-1)" }}>
        <Link to={`/properties/${id}`} style={{ color: "var(--accent-11)", fontSize: 13, textDecoration: "none" }}>← Property</Link>
        <Text size="2" weight="medium">Trace · every rendered item on this page, back to its source</Text>
        {drift.missing.length > 0 && <Badge color="red" title={drift.missing.join(", ")}>{drift.missing.length} wire(s) lost their element</Badge>}
        {drift.untraced.length > 0 && <Badge color="amber" title={drift.untraced.join(", ")}>{drift.untraced.length} tagged but untraced</Badge>}
        {drift.missing.length === 0 && <Badge color="jade">all wires attached</Badge>}
        <div style={{ marginLeft: "auto", display: "flex", gap: 4, alignItems: "center" }}>
          <button onClick={() => ctlRef.current.zoomBy(1 / 1.25)} style={{ padding: "2px 10px", border: "1px solid var(--gray-6)", borderRadius: 4, background: "white", cursor: "pointer" }}>−</button>
          <button onClick={() => ctlRef.current.zoomBy(1.25)} style={{ padding: "2px 10px", border: "1px solid var(--gray-6)", borderRadius: 4, background: "white", cursor: "pointer" }}>+</button>
          <button onClick={() => ctlRef.current.fit()} style={{ padding: "2px 10px", border: "1px solid var(--gray-6)", borderRadius: 4, background: "white", cursor: "pointer", fontSize: 12 }}>Fit all</button>
          <Text size="1" style={{ color: "var(--gray-9)", marginLeft: 8 }}>hover either side · scroll pans · ⌘-scroll zooms</Text>
        </div>
      </div>
      <div className="flex flex-1 overflow-hidden relative">
        <svg ref={svgRef} className="absolute top-0 left-0 pointer-events-none" style={{ zIndex: 30 }} />
        <div className="relative overflow-hidden" style={{ flex: 1, background: "var(--gray-1)" }}>
          <div ref={hostRef} className="flex items-start gap-24 absolute" style={{ transformOrigin: "0 0" }} />
        </div>
        <div ref={contRef} style={{ width: "40%", minWidth: 520, position: "relative", overflow: "hidden", borderLeft: "1px solid var(--gray-6)", background: "white" }}>
          <iframe ref={iframeRef} src={`/properties/${id}?embed=1`} title="live page" style={{ border: 0 }} />
        </div>
      </div>
    </div>
  );
}
