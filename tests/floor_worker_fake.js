// floor_worker_fake.js - floor-web/floor-worker.js against a stand-in Pyodide: no Python runs. It records what the
// worker fetches, the environment it sets for each build, each script it runs (argv) and the progress it posts.
// tests/test_floor_web_build.py runs it: node floor_worker_fake.js <floor-worker.js> <builds json>
// (builds: a list of option objects, built one after another in one worker); prints a JSON report, one entry per build.
"use strict";
const fs = require("fs");
const vm = require("vm");

const src = fs.readFileSync(process.argv[2], "utf8");
const builds = JSON.parse(process.argv[3]);
const STOCK_MD5 = /var STOCK_MD5 = "([0-9a-f]{32})"/.exec(src)[1];

const files = new Map();                             // the stand-in Pyodide file system
let cur = null;                                      // the report entry of the build running now

function exists(p) { return files.has(p); }
function write(p, d) { files.set(p, typeof d === "string" ? Buffer.from(d) : Buffer.from(d)); }
const FS = {
  mkdirTree() {},
  writeFile(p, d) { write(p, d); },
  readFile(p, o) {
    if (!exists(p)) { const e = new Error("ENOENT " + p); e.code = "ENOENT"; throw e; }
    return o && o.encoding === "utf8" ? files.get(p).toString("utf8") : new Uint8Array(files.get(p));
  },
  unlink(p) { if (!exists(p)) throw new Error("ENOENT " + p); files.delete(p); },
  rename(a, b) { if (!exists(a)) throw new Error("ENOENT " + a); files.set(b, files.get(a)); files.delete(a); },
};
const LIVE = JSON.stringify({ mirror: "0x1000", dm_cfg: "0x1001fb34" });
function run(argv) {                                 // the DRIVER's run(): what each script would leave behind
  argv = Array.from(argv);
  cur.runs.push(argv);
  const s = argv[0].split("/").pop();
  if (s === "hxf.py") write(argv[3], "l6ia");
  else if (s === "l6ia_verify.py") return "ALL OK\n";
  else if (s === "floor_hxf.py") write(argv[3], "hxf");
  else if (s === "build_floor2.py") {
    const out = argv[argv.indexOf("-o") + 1];
    write(out, "hxf"); write(out + ".live.json", LIVE); write(out + ".log", "log");
    write(out + ".fn6c.json", "{}"); write(out + ".fn2.json", "{}");
  } else if (s === "stage_look.py" && argv[1] === "--l6ia") write(argv[3], "l6ia");
  else if (s === "stage_sidechain.py" && argv[1] === "--graphs") write(argv[3], "l6ia");
  else if (s === "stage_sidechain.py" && argv[1] === "--check") return "ok\n";
  else if (s.startsWith("stage_")) {
    write(argv[2], "l6ia");
    if (s === "stage_main.py") write(argv[2] + ".live.json", LIVE);
  }
  return s + " ran\n";
}
function md5(p) { return p === "/work/stock.hxf" ? STOCK_MD5 : "0123456789abcdef0123456789abcdef"; }
function setenv(env) { cur.env = Object.fromEntries(env instanceof Map ? env : Object.entries(env)); }
const py = {
  FS, loadPackage: async () => {}, toPy: (x) => x,
  runPython(code) {                                  // the DRIVER, or the worker's clean-up: rmtree('<folder>')
    const m = /rmtree\('([^']+)'/.exec(code);
    if (m) for (const p of Array.from(files.keys())) if (p.startsWith(m[1] + "/")) files.delete(p);
  },
  globals: { get: (n) => ({ run, md5, setenv })[n] },
};

const ctx = {
  console, Uint8Array, ArrayBuffer, Map, Object, JSON, Promise, Error, String,
  importScripts() {},
  loadPyodide: async () => py,
  fetch: async (url) => { cur.fetched.push(url); return { ok: true, arrayBuffer: async () => new ArrayBuffer(4) }; },
};
ctx.self = ctx;
let resolve = null;
ctx.postMessage = (m) => {
  if (m.type === "progress") cur.progress.push([m.step, m.of]);
  if (m.type === "done" || m.type === "error") {
    cur.result = m.type === "done" ? { file: m.file, mix: m.mix, reference: m.reference, live: !!m.live } : { error: m.text };
    resolve();
  }
};
vm.createContext(ctx);
vm.runInContext(src, ctx);

(async () => {
  const report = [];
  for (const options of builds) {
    cur = { options, fetched: [], env: null, runs: [], progress: [], result: null };
    await new Promise((r) => { resolve = r; ctx.onmessage({ data: { stock: new ArrayBuffer(8), options } }); });
    cur.left = Array.from(files.keys()).filter((p) => p.startsWith("/work/"));
    report.push(cur);
  }
  process.stdout.write(JSON.stringify(report));
})();
