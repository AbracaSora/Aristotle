import { defineConfig } from "vitest/config";
import vue from "@vitejs/plugin-vue";

const mapFlow = "src/__tests__/map-flow.test.ts";

export default defineConfig({
    plugins: [vue()],
    test: {
        projects: [
            { extends: true, test: { name: "unit", include: ["src/**/*.test.ts"], exclude: [mapFlow] } },
            {
                extends: true,
                test: { name: "map", include: [mapFlow], environment: "./src/__tests__/map-environment.ts" },
            },
        ],
    },
});
