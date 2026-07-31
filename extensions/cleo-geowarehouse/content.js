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

// GW shows a promo dialog (gema3g-ab-testing-image-dialog, Angular Material)
// on the first property view after login. Its dark backdrop sits over the
// report and was corrupting first captures. Detect any showing Material
// backdrop; flip the "do not show again" switch when it's that promo dialog,
// close it, and hold the capture until the backdrop is gone.
function overlayBlocking() {
  const b = document.querySelector(".cdk-overlay-backdrop-showing");
  return !!(b && b.offsetParent !== null);
}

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
// The clicks MUST run in the page's main world (via the background worker +
// chrome.scripting): GW's Angular handlers ignore isolated-world clicks.
let expandClicks = 0; // per-capture telemetry, written into the version stamp

function expandDisclosures(done, round = 0) {
  if (round >= EXPAND_ROUNDS) { done(); return; }
  chrome.runtime.sendMessage({ type: "cleo-gw-expand" }, (resp) => {
    void chrome.runtime.lastError;
    const clicked = resp && typeof resp.clicked === "number" ? resp.clicked : 0;
    expandClicks += clicked;
    if (clicked > 0) {
      setTimeout(() => expandDisclosures(done, round + 1), EXPAND_WAIT_MS);
    } else {
      done();
    }
  });
}

const captured = new Set();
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

function tryCapture() {
  if (!document.getElementById(READY_ID)) return;
  const key = urlPin() || currentPin() || location.href;
  if (!key || captured.has(key)) return;

  clearTimeout(timer);
  timer = setTimeout(() => {
    if (!document.getElementById(READY_ID)) return; // panel gone again
    const pin = currentPin() || urlPin();
    const k = urlPin() || pin || location.href;
    if (captured.has(k)) return;

    // A modal backdrop over the report means the snapshot would be corrupted.
    // Dismiss and retry — the key is NOT marked captured, so the observer or
    // this timer will bring us back once the dialog is gone.
    if (overlayBlocking()) {
      dismissDialogs();
      setTimeout(tryCapture, 900);
      return;
    }
    captured.add(k);
    expandClicks = 0;

    // Expand truncated disclosures first, then snapshot the settled DOM.
    expandDisclosures(() => {
      // Version stamp — makes every capture self-identify which extension
      // build produced it and what the expansion pass did.
      const ver = chrome.runtime.getManifest().version;
      const html = "<!DOCTYPE html>\n" + document.documentElement.outerHTML +
        "\n<!-- cleo-gw-capture v" + ver + " expanded=" + expandClicks + " -->";
      // Encode here (content script has full window APIs) so the worker just saves.
      const b64 = btoa(unescape(encodeURIComponent(html)));
      chrome.runtime.sendMessage(
        { type: "cleo-gw-capture", b64, pin, url: location.href },
        () => void chrome.runtime.lastError // ignore "no receiver" noise
      );
    });
  }, SETTLE_MS);
}

const observer = new MutationObserver(() => tryCapture());
observer.observe(document.documentElement, { childList: true, subtree: true });
document.addEventListener("DOMContentLoaded", tryCapture);
tryCapture();

// Tell the background worker the capture script is alive on this GW page —
// this is what proves (in the toolbar badge + popup) that capture is actually
// reaching GeoWarehouse, not silently dead.
chrome.runtime.sendMessage(
  { type: "cleo-gw-alive", url: location.href },
  () => void chrome.runtime.lastError
);
