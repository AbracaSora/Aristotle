import { defineConfig } from "@playwright/test";
import base, { testServers } from "./playwright.config";

const uiPort = 15184;
process.env.ARISTOTLE_E2E_MASTERY = "1";
export default defineConfig({
    ...base,
    testDir: "./tests/mastery",
    timeout: 60_000,
    outputDir: "test-results/mastery",
    use: { ...base.use, baseURL: `http://127.0.0.1:${uiPort}` },
    webServer: testServers(18024, uiPort, process.env.ARISTOTLE_E2E_PREVIEW === "1" ? "preview" : "dev"),
});
