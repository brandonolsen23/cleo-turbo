// Cleo Turbo — GeoWarehouse capture (background service worker).
//
// Receives a base64 HTML snapshot from the content script and saves it into
// Downloads/GeoWarehouse/gw-ingest-data/ as geowarehouse-<ISO>.html — exactly
// where the Cleo GW ingester looks. Silent (no Save-As) as long as Chrome's
// "Ask where to save each file before downloading" setting is OFF.
//
// The page screenshot goes to a SEPARATE folder (gw-ingest-images) on purpose:
// the ingester globs the data folder and must keep seeing only .html there.
// The two files share a filename stem, so html <-> png pairing is exact.
//
// The toolbar icon doubles as a status light: GREEN badge = armed & watching,
// YELLOW flash = a report was just captured, RED = a save failed.

const SUBDIR = "GeoWarehouse/gw-ingest-data";
const IMGDIR = "GeoWarehouse/gw-ingest-images";
const GREEN = "#1a7f5a";
const YELLOW = "#e0a800";
const RED = "#b42318";

// ---------------------------------------------------------------------------
// THE RECORD GATE. Nothing is written unless it is actually a property report.
//
// Added 2026-08-11. The Realtrack capture in cleo-infinity has had this since
// it was built (every save must end `RT<id></font></body>`); GeoWarehouse had
// no equivalent, so the worker wrote whatever base64 it was handed, incremented
// the counter and flashed YELLOW "SAVE". A torn-down capture was indis-
// tinguishable from a good one. Measured over the whole saved corpus:
// 1,256 of 1,682 files are real reports, 366 are the app shell with the report
// unmounted, 42 are "Signing in...", 18 are other. One in four files is junk
// and every one of them was reported as a successful save.
//
// The test: the registry panel container AND at least one stated registry
// value. Verified 2026-08-11 against all 1,682 saved files — every signal
// below is present on 1,256/1,256 reports and 0/426 non-reports. Deliberately
// a set rather than a single id, so GeoWarehouse renaming one field degrades
// instead of blocking every capture. Deliberately NOT `sum-h1-address`
// (present on only 1,173 of 1,256) and NOT anything in the MPAC block
// (3.2% of real reports have no MPAC block at all).
const GATE_PANEL = "pr-expansion-panel-registry";
const GATE_VALUES = ['id="reg-pin"', 'id="reg-on"', 'id="reg-ot"',
                     'id="reg-lrs"', 'id="reg-gw-address"'];

// Decode and test the ACTUAL bytes about to hit disk, not a flag the content
// script sends us. A gate that trusts its caller is not a gate.
function recordGate(b64) {
  let html;
  try { html = atob(b64); }
  catch (e) { return "snapshot would not decode"; }
  if (html.length < 50000) return "snapshot too small to be a report (" + html.length + " bytes)";
  if (html.indexOf(GATE_PANEL) === -1) return "no registry panel — report was not on the page";
  if (!GATE_VALUES.some((v) => html.indexOf(v) !== -1)) return "registry panel present but states no values";
  return "";
}

function setIdleBadge() {
  chrome.action.setBadgeBackgroundColor({ color: GREEN });
  chrome.storage.local.get({ count: 0 }, (s) => {
    chrome.action.setBadgeText({ text: s.count ? String(s.count) : "ON" });
  });
}

function flash(color, text, thenIdle = true) {
  chrome.action.setBadgeBackgroundColor({ color });
  chrome.action.setBadgeText({ text });
  if (thenIdle) setTimeout(setIdleBadge, 1800);
}

chrome.runtime.onStartup.addListener(setIdleBadge);
chrome.runtime.onInstalled.addListener(setIdleBadge);
setIdleBadge();

function stamp() {
  // toISOString() with ':' and '.' swapped to '-', matching existing captures.
  return "geowarehouse-" + new Date().toISOString().replace(/[:.]/g, "-");
}

// Walk the Sales History paginator and merge every page into one table.
// Runs in the page's MAIN world: GW's Angular click handlers ignore clicks
// dispatched from the isolated content-script world (verified 2026-07-31).
function paginateSalesHistory() {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  return (async () => {
    const pag = document.querySelector("#vs-paginator-tbl");
    const table = document.querySelector("#vs-tbl-sh");
    if (!pag || !table || !table.tBodies.length) {
      return { pages: 0, merged: 0, total: 0, note: "no paginator" };
    }
    const body = table.tBodies[0];
    const label = () => {
      const el = pag.querySelector(".mat-mdc-paginator-range-label");
      return el ? el.textContent.trim() : "";
    };
    const totalFrom = (txt) => {
      const m = txt.match(/of\s+([\d,]+)\s*$/);
      return m ? parseInt(m[1].replace(/,/g, ""), 10) : 0;
    };
    const total = totalFrom(label());
    const key = (tr) => (tr.innerText || "").replace(/\s+/g, " ").trim();

    const seen = new Map();
    const collect = () => {
      for (const tr of Array.from(body.rows)) {
        const k = key(tr);
        if (k && !seen.has(k)) seen.set(k, tr.outerHTML);
      }
    };

    collect();
    let pages = 1;
    for (let i = 0; i < 30; i++) {
      const next = pag.querySelector("button.mat-mdc-paginator-navigation-next");
      if (!next || next.disabled) break;
      const before = label();
      try { next.click(); } catch (e) { break; }
      for (let w = 0; w < 12 && label() === before; w++) await sleep(120);
      await sleep(220);
      collect();
      pages++;
    }

    // Return the widget to page 1 so the saved DOM looks like a normal report.
    const first = pag.querySelector("button.mat-mdc-paginator-navigation-first");
    if (first && !first.disabled) {
      const before = label();
      try { first.click(); } catch (e) { /* leave it wherever it landed */ }
      for (let w = 0; w < 12 && label() === before; w++) await sleep(120);
      await sleep(220);
    }

    // Merge the rows the viewport is not currently showing. Marked, so a reader
    // can always separate what GW painted from what we stitched together.
    const have = new Set(Array.from(body.rows).map(key));
    let merged = 0;
    for (const [k, html] of seen) {
      if (have.has(k)) continue;
      body.insertAdjacentHTML("beforeend", html);
      const added = body.rows[body.rows.length - 1];
      if (added) added.setAttribute("data-cleo-merged", "1");
      merged++;
    }
    return { pages, merged, total, rows: seen.size };
  })();
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg) return;

  // Click every Sales History "More" toggle IN THE PAGE'S MAIN WORLD.
  // Content-script (isolated world) clicks are ignored by GW's Angular
  // handlers — verified 2026-07-31: identical clicks work from main world.
  if (msg.type === "cleo-gw-expand") {
    const tabId = _sender.tab && _sender.tab.id;
    if (tabId == null) { sendResponse({ clicked: 0, err: "no tab" }); return; }
    chrome.scripting.executeScript(
      {
        target: { tabId },
        world: "MAIN",
        func: () => {
          let clicked = 0;
          const links = Array.from(
            document.querySelectorAll('a[id="vs-tbl-link-notes-m-or-l"], a.anchor, button')
          ).filter(
            (el) => el.textContent.trim() === "More" && el.offsetParent !== null
          );
          for (const el of links) {
            try { el.click(); clicked++; } catch (e) { /* keep going */ }
          }
          return clicked;
        },
      },
      (results) => {
        const err = chrome.runtime.lastError
          ? String(chrome.runtime.lastError.message) : "";
        sendResponse({
          clicked: results && results[0] ? (results[0].result || 0) : 0,
          err,
        });
      }
    );
    return true; // async sendResponse
  }

  // Page through the Sales History table and merge every page into the DOM.
  if (msg.type === "cleo-gw-paginate") {
    const tabId = _sender.tab && _sender.tab.id;
    if (tabId == null) { sendResponse({ stats: null, err: "no tab" }); return; }
    chrome.scripting.executeScript(
      { target: { tabId }, world: "MAIN", func: paginateSalesHistory },
      (results) => {
        const err = chrome.runtime.lastError
          ? String(chrome.runtime.lastError.message) : "";
        sendResponse({
          stats: results && results[0] ? results[0].result : null,
          err,
        });
      }
    );
    return true; // async sendResponse
  }

  // Content script reports it's live on a GeoWarehouse page.
  if (msg.type === "cleo-gw-alive") {
    chrome.storage.local.set({ lastAliveAt: Date.now(), lastAliveUrl: msg.url || "" });
    setIdleBadge();
    return;
  }

  // A capture was armed and then abandoned because the report left the page
  // before the snapshot. This is NORMAL — it is what happens every time
  // Brandon opens a property and clicks away within a couple of seconds — so
  // it must not look like an error. It is counted, not alarmed, and the popup
  // shows it so a run of aborts is still visible.
  if (msg.type === "cleo-gw-aborted") {
    chrome.storage.local.get({ aborted: 0 }, (s) => {
      chrome.storage.local.set({
        aborted: s.aborted + 1,
        lastAbortWhy: msg.why || "",
        lastAbortPin: msg.pin || "",
        lastAbortAt: Date.now(),
        lastAbortGaveUp: (msg.attempt || 0) >= (msg.max || 0),
      });
    });
    flash(YELLOW, "RETRY");
    return;
  }

  if (msg.type !== "cleo-gw-capture") return;

  // GATE FIRST — before the stamp, before the screenshot, before anything
  // touches Downloads. Refusing costs nothing; the content script releases the
  // property and tries again.
  const reject = recordGate(msg.b64);
  if (reject) {
    chrome.storage.local.get({ rejected: 0 }, (s) => {
      chrome.storage.local.set({
        rejected: s.rejected + 1,
        lastRejectWhy: reject,
        lastRejectPin: msg.pin || "",
        lastRejectAt: Date.now(),
      });
    });
    flash(RED, "GATE", false);
    sendResponse({ saved: false, why: reject });
    return; // synchronous response; nothing is written
  }

  // One stamp for both files so the html and its screenshot pair exactly.
  const stem = stamp();
  const tab = _sender.tab;

  const saveHtml = () => {
    const name = `${SUBDIR}/${stem}.html`;
    const dataUrl = "data:text/html;charset=utf-8;base64," + msg.b64;
    chrome.downloads.download(
      { url: dataUrl, filename: name, conflictAction: "uniquify", saveAs: false },
      (downloadId) => {
        const ok = !chrome.runtime.lastError && downloadId != null;
        const err = chrome.runtime.lastError ? String(chrome.runtime.lastError.message) : "";
        chrome.storage.local.get({ count: 0 }, (s) => {
          chrome.storage.local.set({
            count: s.count + (ok ? 1 : 0),
            lastFile: name,
            lastPin: msg.pin || "",
            lastUrl: msg.url || "",
            lastAt: Date.now(),
            lastOk: ok,
            lastErr: err,
          });
          if (ok) flash(YELLOW, "SAVE");
          else flash(RED, "ERR", false);
        });
      }
    );
  };

  // Screenshot is best-effort and must never cost us the HTML. captureVisibleTab
  // only works on the active tab of a focused window; if Brandon is looking at
  // another tab we record why and carry on.
  if (!tab || !tab.active) {
    chrome.storage.local.set({ lastImg: "", lastImgErr: "tab not active" });
    saveHtml();
  } else {
    try {
      chrome.tabs.captureVisibleTab(tab.windowId, { format: "png" }, (dataUrl) => {
        const err = chrome.runtime.lastError ? String(chrome.runtime.lastError.message) : "";
        if (!err && dataUrl) {
          const imgName = `${IMGDIR}/${stem}.png`;
          chrome.downloads.download(
            { url: dataUrl, filename: imgName, conflictAction: "uniquify", saveAs: false },
            () => {
              const e2 = chrome.runtime.lastError ? String(chrome.runtime.lastError.message) : "";
              chrome.storage.local.set({ lastImg: e2 ? "" : imgName, lastImgErr: e2 });
              saveHtml();
            }
          );
        } else {
          chrome.storage.local.set({ lastImg: "", lastImgErr: err || "no data" });
          saveHtml();
        }
      });
    } catch (e) {
      chrome.storage.local.set({ lastImg: "", lastImgErr: String(e) });
      saveHtml();
    }
  }

  // The gate passed, so this snapshot IS a report and the key can be marked
  // captured. The download itself is reported separately (badge + popup).
  sendResponse({ saved: true });
});
