import { fileURLToPath } from "node:url";
import { normalizePath } from "vite";
import { defineConfig } from "vitest/config";
import vue from "@vitejs/plugin-vue";

// Use the exact path so a hidden checkout directory cannot switch the custom renderer to SSR.
const mapFlow = normalizePath(fileURLToPath(new URL("./src/__tests__/map-flow.test.ts", import.meta.url)));

export default defineConfig({
    plugins: [vue()],
    test: {
        testTransformMode: { web: [mapFlow] },
        include: ["src/**/*.test.ts"],
        exclude: ["tests/e2e/**", "node_modules/**"],
    },
});
