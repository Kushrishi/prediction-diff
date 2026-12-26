// Load the browser version, run both bundled examples and bad files, and check results.
// WEB_DIST: built folder (python web/build.py web/dist). PYODIDE_DIR: optional local
// Pyodide "full" folder served in place of jsDelivr (for offline runs).
const { chromium } = require("playwright");
const http = require("http");
const fs = require("fs");
const path = require("path");

const dist = path.resolve(process.env.WEB_DIST || "web/dist");
const types = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".csv": "text/csv", ".whl": "application/zip" };
const server = http.createServer((req, res) => {
  const file = path.join(dist, decodeURIComponent(new URL(req.url, "http://x").pathname));
  const target = file.endsWith(path.sep) ? path.join(file, "index.html") : file;
  if (!target.startsWith(dist) || !fs.existsSync(target)) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { "content-type": types[path.extname(target)] || "application/octet-stream" });
  fs.createReadStream(target).pipe(res);
});

(async () => {
  await new Promise((resolve) => server.listen(0, resolve));
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {});
  const page = await browser.newPage();
  const failures = [];
  page.on("pageerror", (error) => failures.push(error.message));
  if (process.env.PYODIDE_DIR) {
    await page.route("https://cdn.jsdelivr.net/pyodide/**", (route) => {
      const name = new URL(route.request().url()).pathname.split("/").pop();
      route.fulfill({ path: path.join(process.env.PYODIDE_DIR, name) });
    });
  }
  const outside = [];
  page.on("request", (request) => {
    const url = request.url();
    if (request.method() !== "GET" && !url.startsWith(base)) outside.push(url);
  });
  await page.goto(base);
  await page.waitForFunction(() => !document.getElementById("example").disabled, null, { timeout: 180000 });
  await page.click("#example");
  await page.waitForSelector("#results:not([hidden])", { timeout: 60000 });
  const verdict = await page.textContent("#verdict");
  const cards = await page.textContent("#cards");
  const groups = await page.textContent("#groups");
  const check = (ok, message) => { if (!ok) failures.push(message); };
  check(verdict === "Blocked" && (await page.textContent("#verdict-reason")).includes("violated"), `verdict: ${verdict}`);
  check(cards.includes("899") && cards.includes("48") && cards.includes("-4.23 pts"), `cards: ${cards}`);
  check(groups.includes('digit = "1"'), `groups: ${groups}`);
  const frame = page.frameLocator("#report");
  await frame.locator("body").waitFor();
  check((await frame.locator("body").textContent()).includes("candidate"), "report frame empty");

  await page.click("#search-example");
  await page.waitForFunction(() => document.getElementById("cards").textContent.includes("1,109"), null, { timeout: 60000 });
  const searchCards = await page.textContent("#cards");
  const searchGroups = await page.textContent("#groups");
  check(searchCards.includes("136") && searchCards.includes("-10.64 pts"), `search cards: ${searchCards}`);
  check(searchGroups.includes('cited_abstracts = "1"'), `search groups: ${searchGroups}`);

  await page.setInputFiles("#policy", { name: "p.json", mimeType: "application/json", buffer: Buffer.from("{}") });
  await page.setInputFiles("#outcomes", { name: "o.csv", mimeType: "text/csv", buffer: Buffer.from("case_id,baseline,candidate\nq1,pass,maybe\n") });
  check((await page.textContent("#mode-note")).includes("policy file is ignored"), "no note that the policy file is ignored");
  await page.click("#run");
  await page.waitForSelector("#status.error", { timeout: 30000 });
  check((await page.textContent("#status")).includes("o.csv: line 2") && (await page.textContent("#status")).includes("not a pass or fail value"), `bad outcomes: ${await page.textContent("#status")}`);
  await page.setInputFiles("#outcomes", []);

  await page.setInputFiles("#policy", { name: "p.json", mimeType: "application/json", buffer: Buffer.from("{}") });
  await page.setInputFiles("#predictions", { name: "c.csv", mimeType: "text/csv", buffer: Buffer.from("a,b\n1,2\n") });
  await page.setInputFiles("#metadata", []);
  await page.click("#run");
  // Errors name the file that has the problem and what was found in it.
  await page.waitForFunction(() => document.getElementById("status").textContent.includes("c.csv"), null, { timeout: 30000 }).catch(() => {});
  const badStatus = await page.textContent("#status");
  check(badStatus.startsWith("Could not compare: c.csv:") && badStatus.includes("found a,b"), `bad input not reported: ${badStatus}`);

  // A new file takes the old result away, and the files cannot change during a run.
  await page.click("#example");
  await page.waitForSelector("#results:not([hidden])", { timeout: 60000 });
  check(await page.evaluate(() => !document.getElementById("policy").files.length), "an example leaves unused files in the form");
  await page.setInputFiles("#outcomes", { name: "one.csv", mimeType: "text/csv", buffer: Buffer.from("case_id,baseline,candidate\nq1,pass,pass\n") });
  check(!(await page.isVisible("#results")), "old results stay on screen beside a new file");
  check((await page.textContent("#status")) === "Ready. Press Compare.", `status after a new file: ${await page.textContent("#status")}`);
  const locked = await page.evaluate(() => { document.getElementById("run").click(); return document.getElementById("outcomes").disabled; });
  check(locked, "the file can be changed during a comparison");
  await page.waitForSelector("#results:not([hidden])", { timeout: 60000 });
  check((await page.textContent("#verdict-reason")).includes("too few cases to decide"), "one test case passes without a warning");
  check(outside.length === 0, `non-GET requests left the page: ${outside}`);
  await page.screenshot({ path: path.join(dist, "..", "web-app.png"), fullPage: false });
  await browser.close();
  server.close();
  if (failures.length) { console.error(failures.join("\n")); process.exit(1); }
  console.log("browser version ok");
})().catch((error) => { console.error(error); process.exit(1); });
