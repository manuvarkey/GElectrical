// SPDX-License-Identifier: GPL-3.0-or-later
import { createApp } from "vue";
import { Dark, Quasar } from "quasar";
import "quasar/src/css/index.sass";
import "@kavilgroup/engineering-ui/style.css";
import { bindQuasarDark, bindQuasarIcons, useTheme } from "@kavilgroup/engineering-ui/theme";
import App from "./App.vue";
import { inTauri } from "./services/transport";
import "./app.css";

// Packaged-app check (M5): GELECTRICAL_POC_AUTORUN=1 runs the sidecar proof-of-concept page
if (inTauri()) {
  const { invoke } = await import("@tauri-apps/api/core");
  if (await invoke<boolean>("poc_autorun")) window.location.replace("sidecar-poc/index.html");
}

// Theme style "desktop" until the program settings say otherwise (useProperties)
useTheme({ initial: "system", initialStyle: "desktop" });
bindQuasarDark(Dark);

const app = createApp(App).use(Quasar, { plugins: { Dark }, config: { ripple: false } });
bindQuasarIcons(app.config.globalProperties.$q);
app.mount("#app");
