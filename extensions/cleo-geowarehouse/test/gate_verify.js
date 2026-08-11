const fs = require("fs"), path = require("path");

// Extract the gate VERBATIM from the shipped background.js. Re-typing it here
// would test a copy, not the code that runs.
const src = fs.readFileSync(__dirname + "/../background.js", "utf8");
const start = src.indexOf("const GATE_PANEL");
const end   = src.indexOf("\n}", src.indexOf("function recordGate")) + 2;
if (start < 0 || end < 2) { console.error("could not extract gate"); process.exit(2); }
const block = src.slice(start, end);
console.log("--- gate source under test (" + block.split("\n").length + " lines) ---");
const recordGate = new Function(block + "\nreturn recordGate;")();

const dir = "/Users/brandonolsen/Developer/cleo-turbo/engines/gw/pipeline/html";
const files = fs.readdirSync(dir).filter(f => f.endsWith(".html")).sort();

// Independent ground truth: does the file actually state a property report?
// Deliberately a DIFFERENT test from the gate's, so agreement means something.
const truth = h => /id="reg-gw-address"|id="reg-pin"|id="reg-on"|id="sum-h1-address"|pr-expansion-panel-registry|id="reg-ot"/.test(h);

let tp=0, tn=0, fp=[], fn=[], minReport=Infinity, minReportFile="";
const why = {};
for (const f of files) {
  const h = fs.readFileSync(path.join(dir, f), "utf8");
  const isReport = truth(h);
  const b64 = Buffer.from(h, "utf8").toString("base64");
  const reject = recordGate(b64);
  if (isReport) { if (h.length < minReport) { minReport = h.length; minReportFile = f; } }
  if (isReport && !reject) tp++;
  else if (!isReport && reject) { tn++; why[reject] = (why[reject]||0)+1; }
  else if (isReport && reject) fn.push([f, reject, h.length]);
  else fp.push(f);
}
console.log();
console.log("files tested                :", files.length);
console.log("real reports PASSED the gate:", tp);
console.log("non-reports BLOCKED         :", tn);
console.log("FALSE REJECTS (report blocked, data loss):", fn.length);
console.log("FALSE ACCEPTS (junk written, the old bug):", fp.length);
console.log();
console.log("reject reasons:", why);
console.log("smallest real report:", minReport, "bytes —", minReportFile,
            "| size floor is 50000 →", minReport > 50000 ? "SAFE" : "*** FLOOR TOO HIGH ***");
if (fn.length) console.log("false rejects:", fn.slice(0,10));
if (fp.length) console.log("false accepts:", fp.slice(0,10));
process.exit(fn.length || fp.length ? 1 : 0);
