import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdir, mkdtemp } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
const frontend = fileURLToPath(new URL("../../", import.meta.url));
const backend = path.resolve(frontend, "../backend");
const python = process.env.AFTERCLASS_TEST_PYTHON ??
  path.join(backend, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
const reports = path.join(frontend, "playwright-report", "workers");

export async function startWorker(distribution = process.env.AFTERCLASS_TEST_DISTRIBUTION ?? path.join(reports, "../browser-build")) {
    await mkdir(reports, { recursive: true });
    const storage = await mkdtemp(path.join(reports, "worker-"));
    const child = spawn(python, ["tests/playwright_server.py", storage, distribution], {
      cwd: backend, stdio: ["pipe", "pipe", "pipe"], windowsHide: true,
    });
    let log = "";
    let origin;
    let failure;
    const exited = once(child, "exit").catch(() => []);
    function track(chunk) {
      log = (log + chunk.toString()).slice(-12_000);
      origin ??= /AFTERCLASS_TEST_URL=(http:\/\/127\.0\.0\.1:\d+)/.exec(log)?.[1];
    }
    child.stdout.on("data", track);
    child.stderr.on("data", track);
    child.on("error", (error) => { failure = error; });

    async function close() {
      child.stdin.end();
      const timer = setTimeout(() => child.kill(), 5000);
      try { await exited; } finally { clearTimeout(timer); }
    }
    try {
      const deadline = Date.now() + 25_000;
      while (Date.now() < deadline && !failure && child.exitCode === null) {
        if (origin && await fetch(origin + "/health").then((res) => res.ok, () => false)) break;
        await new Promise((resolve) => setTimeout(resolve, 100));
      }
      if (!origin || failure || child.exitCode !== null || Date.now() >= deadline) {
        throw new Error("Isolated Playwright worker failed to start. Run npm run test:e2e to build the local test UI. " + (failure ?? log));
      }
      return { origin, close };
    } catch (error) {
      await close();
      throw error;
    }
}
