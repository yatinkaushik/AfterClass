import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  testMatch: /.*\.spec\.ts/,
  timeout: 30000,
  use: {
    headless: true,
    serviceWorkers: "block",
  },
});
