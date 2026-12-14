import { defineConfig, devices } from "@playwright/test";
import { testServers } from "./playwright.config";

export default defineConfig({
  testDir: "./tests/e2e",
  testMatch: "graph-*.spec.ts",
  workers: 1,
  timeout: 60_000,
  use: {
    ...devices["Desktop Chrome"], baseURL: "http://127.0.0.1:15181", trace: "retain-on-failure",
    ...(process.env.PLAYWRIGHT_CHANNEL ? {channel:process.env.PLAYWRIGHT_CHANNEL} : {}),
  },
  webServer: testServers(18022, 15181, "dev", true),
});
