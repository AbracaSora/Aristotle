import { defineConfig, devices, type PlaywrightTestConfig } from "@playwright/test";
import { existsSync } from "node:fs";
import path from "node:path";

const repoRoot = path.resolve(process.cwd(), "../..");
const userUv = path.join(process.env.HOME || ".", ".local/bin/uv");
const uv = process.env.UV_BIN || (existsSync(userUv) ? userUv : "uv");
// A dedicated database: E2E must never seed or mutate the developer's business DB.
const apiPort = 18021;
const uiPort = 15180;
const uiScript = process.env.ARISTOTLE_E2E_PREVIEW === "1" ? "preview" : "dev";

export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 30_000,
  fullyParallel: false,
  retries: process.env.CI ? 2 : 0,
  reporter: "list",
  use: {
    baseURL: `http://127.0.0.1:${uiPort}`,
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
    ...(process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {}),
  },
  projects: [
    {name:"已发布课程", testIgnore:["graph-*.spec.ts", "registration.spec.ts"]},
    {name:"知识图谱", testMatch:["graph-*.spec.ts", "registration.spec.ts"], use:{baseURL:"http://127.0.0.1:15181"}},
  ],
  webServer: [...testServers(apiPort, uiPort, uiScript), ...testServers(18022, 15181, uiScript, true)],
});

export function testServers(
  apiPort: number, uiPort: number, mode: "dev" | "preview" | "demo", graphOnly = false,
): Extract<PlaywrightTestConfig["webServer"], unknown[]> {
  const dist = "../../.local/student-demo-client-" + apiPort;
  const serve = mode === "demo"
    ? `npm run build -- --outDir ${dist} --emptyOutDir && npm run preview -- --outDir ${dist}`
    : `npm run ${mode} --`;
  return [
    {
      command: `"${uv}" run --locked python code/frontend/tests/e2e/server.py ${apiPort}`,
      cwd: repoRoot,
      env: { PYTHON_DOTENV_DISABLED: "1", ARISTOTLE_DELETION_JOURNAL: "", ARISTOTLE_E2E_GRAPH_ONLY: graphOnly ? "1" : "0" },
      url: `http://127.0.0.1:${apiPort}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `${serve} --host 127.0.0.1 --port ${uiPort} --strictPort`,
      cwd: ".",
      env: { ARISTOTLE_BACKEND_URL: `http://127.0.0.1:${apiPort}`, VITE_API_BASE_URL: "/api/v1" },
      url: `http://127.0.0.1:${uiPort}`,
      reuseExistingServer: false,
      timeout: mode === "demo" ? 120_000 : 30_000,
    },
  ];
}
