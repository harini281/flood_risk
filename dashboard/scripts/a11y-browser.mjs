// Accessibility check in a real browser, including colour contrast, on every public page in
// the Civic light and Calm navy themes. Needs the app running (docker compose up) and Chrome or Edge.
//
//   node scripts/a11y-browser.mjs [base URL]        (default http://localhost:5173/)
//   BROWSER=/path/to/chrome node scripts/a11y-browser.mjs
//
// Exits 1 if any page has a serious or critical axe-core problem.
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";

const BASE = (process.argv[2] ?? "http://localhost:5173/").replace(/\/?$/, "/");
const CANDIDATES = [
  process.env.BROWSER,
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
].filter(Boolean);
const BROWSER = CANDIDATES.find((p) => existsSync(p));
if (!BROWSER) {
  console.error("No Chrome or Edge found; set BROWSER to its path.");
  process.exit(2);
}
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

const PAGES = [
  "#/", "#/command", "#/map", "#/map3d", "#/replay", "#/transparency", "#/about", "#/signin", "#/signup",
  "#/forgot", "#/demo/warnings", "#/admin", "#/report", "#/explore?lat=6.9271&lon=79.8612&name=Colombo",
  "#/trips", "#/welcome", "#/places", "#/privacy",
];

const PORT = 9300 + Math.floor(Math.random() * 400);
const profile = mkdtempSync(join(tmpdir(), "a11y-"));
const browser = spawn(BROWSER, [
  "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`, "--no-first-run",
  "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "about:blank",
]);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const finish = (code) => {
  browser.kill();
  setTimeout(() => {
    try {
      rmSync(profile, { recursive: true, force: true });
    } catch {
      /* the browser may still hold a file; the OS cleans temp */
    }
    process.exit(code);
  }, 800);
};

let target;
for (let i = 0; i < 160 && !target; i++) {
  try {
    target = (await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()).find((t) => t.type === "page");
  } catch {}
  if (!target) await sleep(250);
}
if (!target) {
  console.error("The browser did not start.");
  finish(2);
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let seq = 0;
const pending = new Map();
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) {
    pending.get(m.id)(m);
    pending.delete(m.id);
  }
});
const send = (method, params = {}) =>
  new Promise((r) => {
    const id = ++seq;
    pending.set(id, r);
    ws.send(JSON.stringify({ id, method, params }));
  });
const ev = async (expression) =>
  (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result?.result?.value;

await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
let problems = 0;
for (const theme of ["light", "dark"]) {
  await send("Page.navigate", { url: BASE });
  await sleep(1500);
  await ev(`localStorage.setItem("flood-theme", ${JSON.stringify(theme)})`);
  // The theme is read when a page loads, and hash links don't reload, so reload now and
  // check it took effect before testing.
  await send("Page.reload");
  await sleep(1500);
  const applied = await ev(`document.documentElement.dataset.theme`);
  if (applied !== theme) {
    console.error(`Could not switch to the ${theme} theme (got ${applied}).`);
    finish(2);
  }
  for (const page of PAGES) {
    await send("Page.navigate", { url: BASE + page });
    await send("Page.reload");
    for (let i = 0; i < 60; i++) {
      if (await ev(`!!document.querySelector("h1") && !document.querySelector(".skeleton, [aria-busy=true]")`)) break;
      await sleep(250);
    }
    await sleep(2500);
    await ev(AXE);
    const found = await ev(`axe.run(document, { resultTypes: ["violations"] }).then((r) =>
      r.violations.filter((v) => v.impact === "serious" || v.impact === "critical")
        .map((v) => v.id + ": " + v.help + " [" + v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ") + "]"))`);
    const list = found ?? ["axe did not run"];
    problems += list.length;
    console.log(`${list.length ? "FAIL" : "ok  "} ${theme.padEnd(5)} ${page}`);
    for (const p of list) console.log(`       ${p}`);
  }
}
console.log(problems ? `\n${problems} serious or critical problems.` : "\nNo serious or critical problems.");
finish(problems ? 1 : 0);
