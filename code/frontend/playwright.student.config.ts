import { chromium, defineConfig, devices } from "@playwright/test";
import { existsSync } from "node:fs";
import { testServers } from "./playwright.config";

const diagnosis = "点图练习与知识点复习";
const uiPort = 15280;

export default defineConfig({
  testDir: "./tests/e2e",
  metadata: { studentDemo: true },
  workers: 1,
  retries: 0,
  timeout: 30 * 60_000,
  outputDir: "../../.local/student-demo",
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"],
    viewport: { width: 1440, height: 810 },
    baseURL: `http://127.0.0.1:${uiPort}`,
    headless: false,
    actionTimeout: 15_000,
    channel: process.env.PLAYWRIGHT_CHANNEL || (existsSync(chromium.executablePath()) ? undefined : "chrome"),
    launchOptions: { slowMo: 450 },
  },
  projects: [
    { name: diagnosis, testMatch: "graph-learning-flow.spec.ts", use:{baseURL:"http://127.0.0.1:15281"} },
    { name: "先修解锁与掌握", testMatch: "course-progress.spec.ts", dependencies: [diagnosis] },
  ],
  webServer: [...testServers(18121, uiPort, "demo"), ...testServers(18122, 15281, "demo", true)],
});
