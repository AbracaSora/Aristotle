import { NMessageProvider } from "naive-ui";
import { createApp, h } from "vue";
import App from "./App.vue";
import "./style.css";

createApp({ render: () => h(NMessageProvider, null, { default: () => h(App) }) }).mount("#app");
