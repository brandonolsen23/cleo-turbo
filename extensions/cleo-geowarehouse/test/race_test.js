// Drives the SHIPPED content.js through a fake GeoWarehouse page and asserts
// what it writes. The gate test proves junk can't be saved; this proves the
// race fix works, which is the actual repair.
const fs = require("fs"), vm = require("vm");
const SRC = fs.readFileSync(
  "/Users/brandonolsen/Developer/cleo-turbo/extensions/cleo-geowarehouse/content.js", "utf8");

function makePage() {
  const page = { hasReport: true, pin: "007370023", saves: [], aborts: [], rejects: [], rejectNext: 0, observer: null };
  const el = (t) => ({ textContent: t, offsetParent: {}, scrollIntoView() {}, querySelector: () => null, querySelectorAll: () => [] });
  const sandbox = {
    console, setTimeout, clearTimeout, btoa, unescape, encodeURIComponent, URLSearchParams,
    KeyboardEvent: function () {},
    MutationObserver: function (cb) { page.observer = cb; this.observe = () => {}; },
    window: { scrollTo() {} },
    location: {
      get search() { return page.hasReport ? "?pin=" + page.pin : ""; },
      get href() { return "https://collaboration.geowarehouse.ca/ui/home" + this.search; },
    },
    document: {
      scrollingElement: { scrollTop: 0 },
      documentElement: { get outerHTML() { return page.hasReport ? "<html>REPORT pin=" + page.pin + "</html>" : "<html>MAP SHELL, no report</html>"; } },
      getElementById(id) {
        if (id === "pr-expansion-panel-registry") return page.hasReport ? el("") : null;
        if (id === "reg-pin") return page.hasReport ? el(page.pin) : null;
        if (id === "mainmap-controls-container") return el("");
        return null;
      },
      querySelector: () => null, querySelectorAll: () => [],
      addEventListener() {}, dispatchEvent() {},
    },
    chrome: {
      runtime: {
        lastError: null,
        getManifest: () => ({ version: "1.4.1" }),
        sendMessage(msg, cb) {
          if (msg.type === "cleo-gw-expand") return cb && cb({ clicked: 0 });
          if (msg.type === "cleo-gw-paginate") return cb && cb({ stats: null });
          if (msg.type === "cleo-gw-aborted") { page.aborts.push(msg.why); return cb && cb(); }
          if (msg.type === "cleo-gw-capture") {
            const html = Buffer.from(msg.b64, "base64").toString("utf8");
            // Let a test make the worker's record gate refuse, exactly as
            // background.js does when the bytes are not a property report.
            if (page.rejectNext > 0) {
              page.rejectNext--;
              page.rejects.push(msg.pin);
              return cb && cb({ saved: false, why: "no registry panel" });
            }
            page.saves.push({ pin: msg.pin, isReport: html.includes("REPORT"), html });
            return cb && cb({ saved: true });
          }
          return cb && cb();
        },
      },
    },
  };
  sandbox.self = sandbox; sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  page.poke = () => page.observer && page.observer();
  return page;
}

const wait = (ms) => new Promise(r => setTimeout(r, ms));
let failed = 0;
function check(name, cond, detail) {
  console.log((cond ? "  PASS  " : "  FAIL  ") + name + (detail ? "  — " + detail : ""));
  if (!cond) failed++;
}

(async () => {
  console.log("\n1. Normal capture: report stays on screen");
  {
    const p = makePage(); p.poke();
    await wait(3200);
    check("saved exactly once", p.saves.length === 1, "saves=" + p.saves.length);
    check("the saved file is a report", p.saves[0] && p.saves[0].isReport === true);
    check("no aborts", p.aborts.length === 0);
  }

  console.log("\n2. THE BUG: report torn down during the async tail");
  {
    const p = makePage(); p.poke();
    await wait(1500);            // past the settle check, inside the tail
    p.hasReport = false;         // Brandon opens Comparables
    await wait(2500);
    check("NOTHING was written", p.saves.length === 0, "saves=" + p.saves.length);
    check("the abort was recorded", p.aborts.length >= 1, p.aborts[0] || "");
  }

  console.log("\n3. Recovery: the same property re-captures after an abort");
  {
    const p = makePage(); p.poke();
    await wait(1500); p.hasReport = false;   // click away
    await wait(1800); p.hasReport = true;    // come back to the SAME property
    p.poke();
    await wait(3200);
    check("re-captured after coming back", p.saves.length === 1, "saves=" + p.saves.length);
    check("and it is a real report", p.saves[0] && p.saves[0].isReport === true);
  }

  console.log("\n4. Wrong-property guard: navigate to a different property mid-capture");
  {
    const p = makePage(); p.poke();
    await wait(1500);
    p.pin = "135130052";          // different property, report still rendered
    await wait(2500);
    check("did not save B's page under A's PIN", p.saves.length === 0, "saves=" + p.saves.length);
    check("abort names the reason", (p.aborts[0]||"").includes("another property"), p.aborts[0]||"");
  }

  console.log("\n5. De-dupe still works: repeated pokes on a settled report");
  {
    const p = makePage();
    for (let i = 0; i < 20; i++) p.poke();
    await wait(3200);
    for (let i = 0; i < 20; i++) p.poke();
    await wait(1500);
    check("saved once, not twenty times", p.saves.length === 1, "saves=" + p.saves.length);
  }

  console.log("\n6. Worker refuses: the key is released, not silently marked done");
  {
    const p = makePage();
    p.rejectNext = 1;            // first snapshot gets refused by the record gate
    p.poke();
    await wait(3200);
    check("nothing was written on the refusal", p.saves.length === 0, "saves=" + p.saves.length);
    check("the refusal was seen by the worker", p.rejects.length === 1);
    check("it was recorded as an abort, not a save", p.aborts.some(w => w.includes("record gate")), p.aborts.join(" | "));
    p.poke();                    // property is still open; it must be retryable
    await wait(3200);
    check("the retry then saved it", p.saves.length === 1, "saves=" + p.saves.length);
  }

  console.log("\n7. Give-up cap: a property that never settles stops retrying");
  {
    const p = makePage();
    p.rejectNext = 99;           // refuse everything
    p.poke();
    await wait(14000);
    check("stopped after MAX_ATTEMPTS (3), no infinite loop",
          p.rejects.length === 3, "attempts=" + p.rejects.length);
    check("nothing was ever written", p.saves.length === 0);
  }

  console.log("\n" + (failed ? "*** " + failed + " CHECK(S) FAILED ***" : "all checks passed"));
  process.exit(failed ? 1 : 0);
})();
