// Popup: show capture + liveness status from chrome.storage.local.
function ago(ts) {
  if (!ts) return "never";
  const s = Math.round((Date.now() - ts) / 1000);
  if (s < 60) return s + "s ago";
  if (s < 3600) return Math.round(s / 60) + "m ago";
  if (s < 86400) return Math.round(s / 3600) + "h ago";
  return Math.round(s / 86400) + "d ago";
}

chrome.storage.local.get(
  { count: 0, lastOk: null, lastPin: "", lastAt: 0, lastErr: "", lastAliveAt: 0,
    lastImg: "", lastImgErr: "",
    aborted: 0, lastAbortWhy: "", lastAbortAt: 0, lastAbortGaveUp: false,
    rejected: 0, lastRejectWhy: "", lastRejectAt: 0 },
  (s) => {
    document.getElementById("count").textContent = s.count;

    // Liveness: was the capture script seen on a GW page recently?
    const alive = document.getElementById("alive");
    alive.textContent = ago(s.lastAliveAt);
    alive.className = "v " + (!s.lastAliveAt ? "muted" : (Date.now() - s.lastAliveAt < 86400000 ? "ok" : "warn"));

    const status = document.getElementById("status");
    if (s.lastOk === null) { status.textContent = "no captures yet"; status.className = "v muted"; }
    else if (s.lastOk) { status.textContent = "saved ✓"; status.className = "v ok"; }
    else { status.textContent = "failed"; status.className = "v bad"; }

    document.getElementById("when").textContent = ago(s.lastAt);
    document.getElementById("pin").textContent = s.lastPin || "—";

    // Screenshot is best-effort: it never blocks the HTML save, so say plainly
    // whether the last one landed and why not when it didn't.
    const img = document.getElementById("img");
    if (s.lastImg) { img.textContent = "saved ✓"; img.className = "v ok"; }
    else if (s.lastImgErr) { img.textContent = s.lastImgErr; img.className = "v warn"; }
    else { img.textContent = "—"; img.className = "v muted"; }

    // Aborted captures (report left the page before the snapshot) are normal
    // and self-healing — say so in plain words rather than showing a scary
    // number. A gate rejection is NOT normal once the re-check is in place;
    // if that counter moves, something changed on GeoWarehouse's side.
    const ab = document.getElementById("aborted");
    ab.textContent = s.aborted;
    ab.className = "v " + (s.aborted ? "warn" : "muted");

    const rj = document.getElementById("rejected");
    rj.textContent = s.rejected;
    rj.className = "v " + (s.rejected ? "bad" : "muted");

    const why = document.getElementById("why");
    if (s.rejected && s.lastRejectAt >= s.lastAbortAt) {
      why.textContent = "Gate blocked a save " + ago(s.lastRejectAt) + ": " +
        s.lastRejectWhy + ". Nothing was written. If this keeps happening, " +
        "GeoWarehouse has changed its page and the gate needs updating.";
    } else if (s.aborted) {
      why.textContent = "Last retry " + ago(s.lastAbortAt) + ": " + s.lastAbortWhy +
        ". Normal — you clicked away mid-capture. It re-captures on its own" +
        (s.lastAbortGaveUp ? ", but it gave up on that one; reopen the property." : ".");
    } else {
      why.textContent = "";
    }

    if (s.lastErr) document.getElementById("err").textContent = "Error: " + s.lastErr;
  }
);
