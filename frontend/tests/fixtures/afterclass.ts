import { expect, test as base } from "@playwright/test";
import { startWorker } from "./worker.mjs";

export const test = base.extend<object, { workerOrigin: string }>({
  workerOrigin: [async ({}, use) => {
    const worker = await startWorker();
    try { await use(worker.origin); } finally { await worker.close(); }
  }, { scope: "worker", timeout: 35_000 }],
  baseURL: async ({ workerOrigin }, use) => use(workerOrigin),
});

export { expect };
export type { Page } from "@playwright/test";
