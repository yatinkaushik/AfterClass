import path from "node:path";
import { readFile, readdir } from "node:fs/promises";
import { gzipSync } from "node:zlib";
import { chromium } from "@playwright/test";
import { startWorker } from "./worker.mjs";

const builds = process.argv.slice(2);
if (!builds.length) throw new Error("Pass one or more built frontend directories.");

const browser = await chromium.launch();
try {
  for (const folder of builds) {
    const directory = path.resolve(folder);
    const names = (await readdir(path.join(directory, "assets"))).filter((name) => name.endsWith(".js"));
    const files = await Promise.all(names.map(async (name) => {
      const bytes = await readFile(path.join(directory, "assets", name));
      return { name, bytes: bytes.length, gzip: gzipSync(bytes).length };
    }));
    files.sort((a, b) => b.bytes - a.bytes);
    const worker = await startWorker(directory);
    const result = { folder, chunks: files.length, largestChunks: files.slice(0, 6), routes: {} };
    try {
      for (const route of ["/", "/discover"]) {
        const samples = [];
        for (let i = 0; i < 5; i++) {
          const context = await browser.newContext({ serviceWorkers: "block" });
          try {
            // Keep timing local even when the machine has internet access.
            await context.route("**/*", (request) => request.request().url().startsWith(worker.origin + "/")
              ? request.continue() : request.abort());
            if (route !== "/") {
              const auth = await context.request.post(worker.origin + "/api/v1/auth/dev-demo/aarav.cse");
              if (!auth.ok()) throw new Error("Benchmark sign-in failed.");
            }
            const page = await context.newPage();
            await page.goto(worker.origin + route, { waitUntil: "domcontentloaded" });
            await page.locator("main h1").waitFor({ timeout: 8000 });
            samples.push(await page.evaluate(() => ({
              ms: Math.round(performance.now()),
              files: performance.getEntriesByType("resource")
                .map((entry) => new URL(entry.name).pathname.split("/").pop()).filter((name) => name.endsWith(".js")),
            })));
          } finally {
            await context.close();
          }
        }
        const scripts = files.filter((file) => samples.at(-1).files.includes(file.name));
        const timings = samples.map((sample) => sample.ms);
        result.routes[route] = {
          timings, medianMs: [...timings].sort((a, b) => a - b)[2], scripts: scripts.length,
          bytes: scripts.reduce((sum, file) => sum + file.bytes, 0),
          gzip: scripts.reduce((sum, file) => sum + file.gzip, 0),
        };
      }
      const page = await browser.newPage();
      try {
        await page.goto(worker.origin + "/");
        const cdp = await page.context().newCDPSession(page);
        result.installabilityErrors = (await cdp.send("Page.getInstallabilityErrors")).installabilityErrors;
      } finally {
        await page.context().close();
      }
      console.log(JSON.stringify(result));
    } finally {
      await worker.close();
    }
  }
} finally {
  await browser.close();
}
