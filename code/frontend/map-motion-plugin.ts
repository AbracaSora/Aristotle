import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { createRequire } from "node:module";
import type { Plugin } from "vite";

// Serve the package's browser build to the static iframe in dev and production.
export function mapMotion(): Plugin {
    const require = createRequire(import.meta.url);
    const fileName = "vendor/popmotion.min.js";
    const source = readFileSync(join(dirname(require.resolve("popmotion")), "popmotion.min.js"));
    return {
        name: "map-motion",
        configureServer(server) {
            server.middlewares.use("/" + fileName, (_req, response) => {
                response.setHeader("Content-Type", "text/javascript");
                response.end(source);
            });
        },
        generateBundle() {
            this.emitFile({ type: "asset", fileName, source });
        },
    };
}
