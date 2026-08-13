// Cleo Turbo — GeoWarehouse capture (content script).
//
// GeoWarehouse is an Angular single-page app, so we can't rely on page loads.
// We watch the DOM; when the property registry panel (#pr-expansion-panel-registry)
// is present and the page has settled, we snapshot the fully-rendered HTML and
// hand it to the background worker to save. De-duped per PIN so clicking around
// the same property doesn't save it repeatedly.

const READY_ID = "pr-expansion-panel-registry"; // present only when the report has rendered
const PIN_ID = "reg-pin";                        // used to de-dupe captures
const SETTLE_MS = 1200;                          // let Angular finish painting
const EXPAND_WAIT_MS = 500;                      // per expansion round
const EXPAND_ROUNDS = 4;                         // safety cap on expand cycles
const MAP_SETTLE_MS = 900;                       // let map tiles paint after scrolling up
const RETRY_MS = 1200;                           // after an aborted capture, before re-arming
const MAX_ATTEMPTS = 3;                          // per key, per page session

// GW shows a promo dialog (gema3g-ab-testing-image-dialog, Angular Material)
// on the first property view after login. Its dark backdrop sits over the
// report and was corrupting first captures. Detect any showing Material
// backdrop; flip the "do not show again" switch when it's that promo dialog,
// close it, and hold the capture until the backdrop is gone.
function overlayBlocking() {
  const b = document.querySelector(".cdk-overlay-backdrop-showing");
  return !!(b && b.offsetParent !== null);
}

// ---------------------------------------------------------------------------
// ORPHANED CONTENT SCRIPT. Added 2026-08-13 after this bit us twice in two days.
//
// Reloading the extension at chrome://extensions replaces the worker and the
// popup, but a tab that is ALREADY open keeps the old copy of this script and
// loses its line to the worker. Every chrome.runtime call then throws
// "Extension context invalidated". Because GeoWarehouse is a single-page app,
// clicking between properties is not a page load, so the tab never recovers on
// its own — capture is dead until Cmd-R and nothing anywhere says so. The
// toolbar badge cannot say so either: a dead content script has no way to reach
// the worker that draws it. The only surface that still works is the page.
//
// So: every message goes through send(). If the context is gone we say so ON
// THE PAGE, once, in plain words, and stop trying.
let contextDead = false;

function showDeadBanner() {
  if (document.getElementById("cleo-gw-dead")) return;
  const bar = document.createElement("div");
  bar.id = "cleo-gw-dead";
  bar.setAttribute("style", [
    "position:fixed", "top:0", "left:0", "right:0", "z-index:2147483647",
    "background:#b42318", "color:#fff", "padding:10px 16px",
    "font:600 13px -apple-system,system-ui,sans-serif", "text-align:center",
    "box-shadow:0 2px 8px rgba(0,0,0,.3)",
  ].join(";"));
  bar.textContent =
    "Cleo capture has stopped for this tab — the extension was reloaded. " +
    "Press ⌘R to reload this page, then reopen the property. " +
    "Nothing has been saved since this appeared.";
  (document.body || document.documentElement).appendChild(bar);
}

function contextAlive() {
  try { return !!(chrome.runtime && chrome.runtime.id); }
  catch (e) { return false; }
}

// Chrome can also accept a message and then never call back — the MV3 worker
// had gone to sleep, woke badly, or the port closed. Without a deadline the
// capture chain just stalls with the property stuck "in flight", and that
// property never captures again for the life of the page. Silent, and it looks
// exactly like the bug we set out to fix. So every awaited step has a deadline.
const RESP_TIMEOUT_MS = 8000;

function sendAwait(msg, onResp, onFail) {
  let settled = false;
  const finish = (fn, arg) => { if (settled) return; settled = true; fn(arg); };
  const t = setTimeout(() => finish(onFail, "worker did not answer"), RESP_TIMEOUT_MS);
  const ok = send(msg, (resp) => { clearTimeout(t); finish(onResp, resp); });
  if (!ok) { clearTimeout(t); finish(onFail, "extension was reloaded"); }
}

// One door for every message to the worker. Returns false if it could not be
// delivered, and the caller must treat that as "not saved" — never as success.
function send(msg, cb) {
  if (contextDead) return false;
  if (!contextAlive()) { contextDead = true; showDeadBanner(); return false; }
  try {
    chrome.runtime.sendMessage(msg, (resp) => {
      // The context can die while this callback is pending, and then even
      // READING chrome.runtime.lastError throws. That throw lands outside the
      // try below (different tick), so it has to be caught right here or it
      // surfaces as an uncaught "Extension context invalidated".
      try { void chrome.runtime.lastError; }
      catch (e) { contextDead = true; showDeadBanner(); return; }
      if (cb) cb(resp);
    });
    return true;
  } catch (e) {
    contextDead = true;
    showDeadBanner();
    return false;
  }
}

// Say it the moment it happens, not on the next property he clicks.
//
// The banner alone was still reactive: nothing calls send() until a capture is
// armed, so Brandon could reload the extension, click three properties and only
// then be told. A 5s heartbeat closes that window — the bar appears while he is
// still looking at the page he reloaded from.
const DEAD_CHECK_MS = 5000;
const deadWatch = setInterval(() => {
  if (contextDead) { clearInterval(deadWatch); return; }
  if (!contextAlive()) {
    contextDead = true;
    showDeadBanner();
    clearInterval(deadWatch);
  }
}, DEAD_CHECK_MS);

function dismissDialogs() {
  for (const dlg of document.querySelectorAll("mat-dialog-container")) {
    if (dlg.offsetParent === null) continue;
    const dnsa = dlg.querySelector("#abd-dnsa-toggle-id-button");
    if (dnsa && String(dnsa.className).includes("unselected")) {
      try { dnsa.click(); } catch (e) { /* keep going */ }
    }
    const close = dlg.querySelector(
      '#abd-btn-close, .dialog-close-btn, button[aria-label="Close"]'
    );
    if (close) { try { close.click(); } catch (e) { /* keep going */ } }
  }
  // Generic fallback — Material dialogs close on Escape.
  document.dispatchEvent(
    new KeyboardEvent("keydown", { key: "Escape", keyCode: 27, bubbles: true })
  );
}

// Expand every truncated disclosure before snapshotting — most importantly the
// Sales History "More" toggle (id vs-tbl-link-notes-m-or-l) that hides the full
// "PINs transferred together" list. Without this the capture keeps only the
// first 3 PINs of a package (see docs/property-contract.md §6).
//
// NOTE: the summary panel's "More Owners" control (#sum-owner-show-more) is
// NOT an expander. Its onclick is scrollToElementById0('registry-owner-names'),
// i.e. it only scrolls. The complete owner list is always already in the DOM at
// #reg-on / #registry-owner-names; only #sum-owner-names is visually truncated
// with a trailing "...". Nothing to click. Read #reg-on, never #sum-owner-names.
// Verified 2026-08-07 across every saved report that shows the control.
//
// The clicks MUST run in the page's main world (via the background worker +
// chrome.scripting): GW's Angular handlers ignore isolated-world clicks.
let expandClicks = 0; // per-capture telemetry, written into the version stamp
let pageStats = null; // sales-history pagination telemetry

function expandDisclosures(done, round = 0) {
  if (round >= EXPAND_ROUNDS) { done(); return; }
  sendAwait({ type: "cleo-gw-expand" },
    (resp) => {
      const clicked = resp && typeof resp.clicked === "number" ? resp.clicked : 0;
      expandClicks += clicked;
      if (clicked > 0) {
        setTimeout(() => expandDisclosures(done, round + 1), EXPAND_WAIT_MS);
      } else {
        done();
      }
    },
    // Undeliverable or unanswered means the extension was reloaded under us or
    // the worker is gone. Stop the chain rather than throwing here (this is the
    // line in the "Extension context invalidated" report on 2026-08-11).
    (why) => done(why));
}

// The Sales History table paginates at 10 rows (Material paginator, page-size
// options 5/10/20). Saved captures were reading "1 – 10 of 25" — pages 2 and 3
// were never fetched, so those sales did not exist on disk at all and no parser
// could recover them. Walk every page and merge the rows into one table before
// snapshotting. Merged rows carry data-cleo-merged="1" so a reader can always
// tell which rows GeoWarehouse painted in one view and which we stitched.
function paginateSales(done) {
  sendAwait({ type: "cleo-gw-paginate" },
    (resp) => { pageStats = (resp && resp.stats) || null; done(); },
    (why) => done(why));
}

// Bring the map back into view before the screenshot. The report scrolls, and
// captureVisibleTab only ever sees the current viewport.
function scrollToMap(done) {
  try {
    window.scrollTo(0, 0);
    const map = document.getElementById("mainmap-controls-container")
      || document.querySelector("#pr-panels-open, .property-report");
    if (map && map.scrollIntoView) map.scrollIntoView({ block: "start" });
    const scroller = document.scrollingElement;
    if (scroller) scroller.scrollTop = 0;
  } catch (e) { /* screenshot is best-effort, never block the HTML capture */ }
  setTimeout(done, MAP_SETTLE_MS);
}

const captured = new Set();  // keys whose snapshot was actually handed over
const inFlight = new Set();  // keys whose capture is running RIGHT NOW
const attempts = new Map();  // key -> aborted attempts, capped at MAX_ATTEMPTS
let timer = null;

// Property is selected by the ?pin= query param on /ui/home (SPA navigation).
function urlPin() {
  try { return new URLSearchParams(location.search).get("pin") || ""; }
  catch (e) { return ""; }
}

function currentPin() {
  const el = document.getElementById(PIN_ID);
  return el ? el.textContent.trim() : "";
}

// One definition of "which property are we on", used by both the arming check
// and the re-check below. They MUST agree or the re-check is meaningless.
function currentKey() {
  return urlPin() || currentPin() || location.href;
}

// THE RE-CHECK. Between arming and snapshotting there are 2-3 seconds of
// expand + paginate + scroll work, and until 2026-08-11 nothing looked at the
// page again in that window. GeoWarehouse is an Angular SPA: closing the
// report panel, opening Comparables, searching a new address or clicking
// another parcel unmounts the whole report component tree, and the snapshot
// then saved the map shell with no property in it — 366 of 1,682 saved files
// (21.8%), silently, counted as successful saves.
//
// Two things have to still be true at the instant we read outerHTML:
//   1. the report is on the page at all (the same sentinel we armed on), and
//   2. it is still the SAME property — otherwise we write B's report while
//      recording A's PIN, which is worse than writing nothing.
function stillOn(key) {
  if (!document.getElementById(READY_ID)) return "report left the page";
  if (currentKey() !== key) return "navigated to another property";
  return "";
}

function tryCapture() {
  if (!document.getElementById(READY_ID)) return;
  const key = currentKey();
  if (!key || captured.has(key) || inFlight.has(key)) return;
  if ((attempts.get(key) || 0) >= MAX_ATTEMPTS) return;

  clearTimeout(timer);
  timer = setTimeout(() => {
    if (!document.getElementById(READY_ID)) return; // panel gone again
    const k = currentKey();
    if (!k || captured.has(k) || inFlight.has(k)) return;
    if ((attempts.get(k) || 0) >= MAX_ATTEMPTS) return;
    const pin = currentPin() || urlPin();

    // A modal backdrop over the report means the snapshot would be corrupted.
    // Dismiss and retry — the key is NOT marked captured, so the observer or
    // this timer will bring us back once the dialog is gone.
    if (overlayBlocking()) {
      dismissDialogs();
      setTimeout(tryCapture, 900);
      return;
    }

    // NOT captured.add(k). Until 2026-08-11 the key was burned HERE, before
    // the snapshot existed, so a capture that went bad in the async tail below
    // could never be retried — reopening the property was a no-op for the rest
    // of the page session and only a full reload cleared it. That is why the
    // failure was both silent and sticky. A key is marked captured only once
    // its snapshot has passed the re-check and been handed to the worker;
    // until then it is merely in flight, which stops overlapping captures
    // without giving up on the property.
    inFlight.add(k);
    expandClicks = 0;
    pageStats = null;

    const abort = (why) => {
      inFlight.delete(k);
      const n = (attempts.get(k) || 0) + 1;
      attempts.set(k, n);
      send({ type: "cleo-gw-aborted", why, pin, attempt: n, max: MAX_ATTEMPTS });
      if (n < MAX_ATTEMPTS && !contextDead) setTimeout(tryCapture, RETRY_MS);
    };

    // Expand disclosures, page the sales table, put the map back on screen,
    // then snapshot the settled DOM. `dead` is set when a step could not reach
    // the worker at all.
    expandDisclosures((dead) => dead ? abort(dead) :
      paginateSales((dead2) => dead2 ? abort(dead2) :
      scrollToMap(() => {
      // Look again before reading the DOM. This is the whole fix.
      const gone = stillOn(k);
      if (gone) { abort(gone); return; }

      // Version stamp — makes every capture self-identify which extension
      // build produced it and what the expansion pass did.
      let ver = "?";
      try { ver = chrome.runtime.getManifest().version; }
      catch (e) { abort("extension was reloaded"); return; }
      const pg = pageStats
        ? ` pages=${pageStats.pages} merged=${pageStats.merged} of=${pageStats.total}`
        : "";
      const html = "<!DOCTYPE html>\n" + document.documentElement.outerHTML +
        "\n<!-- cleo-gw-capture v" + ver + " expanded=" + expandClicks + pg + " -->";
      // Encode here (content script has full window APIs) so the worker just saves.
      const b64 = btoa(unescape(encodeURIComponent(html)));
      sendAwait(
        { type: "cleo-gw-capture", b64, pin, url: location.href },
        (resp) => {
          // A capture is only "done" when the worker SAYS it accepted it.
          // Anything else — a refusal from the record gate, or no answer at
          // all because the worker is gone — releases the key so a later
          // attempt can still save it. Treating silence as success is what
          // made the 2026-08-13 failure invisible: the property got marked
          // captured while nothing was ever written to disk.
          if (!resp) { abort("worker did not answer"); return; }
          if (resp.saved === false) { abort("record gate: " + (resp.why || "rejected")); return; }
          captured.add(k);
          inFlight.delete(k);
        },
        (why) => abort(why));
    })));
  }, SETTLE_MS);
}

const observer = new MutationObserver(() => {
  // Once the extension has been reloaded under us this tab can never capture
  // again, so stop burning work on every DOM mutation GeoWarehouse makes.
  if (contextDead) { observer.disconnect(); return; }
  tryCapture();
});
observer.observe(document.documentElement, { childList: true, subtree: true });
document.addEventListener("DOMContentLoaded", tryCapture);
tryCapture();

// Tell the background worker the capture script is alive on this GW page —
// this is what proves (in the toolbar badge + popup) that capture is actually
// reaching GeoWarehouse, not silently dead.
send({ type: "cleo-gw-alive", url: location.href });
