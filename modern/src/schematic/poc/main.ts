// SPDX-License-Identifier: GPL-3.0-or-later
// Entry of the M7 schematic proof-of-concept page (modern/schematic-poc.html).
import { createApp } from "vue";
import "@kavilgroup/engineering-ui/style.css";
import { useTheme } from "@kavilgroup/engineering-ui/theme";
import PocApp from "./PocApp.vue";

useTheme({ initial: new URLSearchParams(location.search).get("theme") === "dark" ? "dark" : "light" });
createApp(PocApp).mount("#app");
