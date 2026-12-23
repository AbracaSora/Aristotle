import { builtinEnvironments } from "vitest/runtime";

// Vue's custom renderer runs in Node but needs client templates, not SSR output.
export default { ...builtinEnvironments.node, name: "map-renderer", viteEnvironment: "client" };
