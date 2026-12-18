// SPDX-License-Identifier: MIT
import { setup, type Preview } from "@storybook/vue3-vite";
import { Dark, Quasar } from "quasar";
import "quasar/src/css/index.sass";
import "../src/style.css";
import {
  bindQuasarDark,
  bindQuasarIcons,
  useTheme,
  type EuiThemePreference,
  type EuiThemeStylePreference,
} from "../src/theme";
import { EuiDropdowns } from "../src/controls";
import { EuiTooltips } from "../src/workspace";

setup((app) => {
  app.use(Quasar, { plugins: { Dark }, config: { ripple: false } });
  bindQuasarIcons(app.config.globalProperties.$q);
});

const theme = useTheme({ initial: "light" });
bindQuasarDark(Dark);

const preview: Preview = {
  globalTypes: {
    theme: {
      description: "EngineeringUI theme",
      toolbar: {
        title: "Theme",
        icon: "mirror",
        items: [
          { value: "light", title: "Light" },
          { value: "dark", title: "Dark" },
          { value: "system", title: "System" },
        ],
        dynamicTitle: true,
      },
    },
    themeStyle: {
      description: "Window style (desktop look)",
      toolbar: {
        title: "Style",
        icon: "paintbrush",
        items: [
          { value: "default", title: "Default" },
          { value: "adwaita", title: "Adwaita (GNOME)" },
          { value: "breeze", title: "Breeze (KDE)" },
          { value: "fluent", title: "Fluent (Windows)" },
        ],
        dynamicTitle: true,
      },
    },
  },
  initialGlobals: { theme: "light", themeStyle: "default" },
  decorators: [
    (story, context) => {
      theme.setPreference((context.globals.theme as EuiThemePreference) || "light");
      theme.setStyle((context.globals.themeStyle as EuiThemeStylePreference) || "default");
      return {
        components: { story, EuiTooltips, EuiDropdowns },
        template: '<div class="eui-story"><story /><EuiTooltips /><EuiDropdowns /></div>',
      };
    },
  ],
  parameters: {
    layout: "padded",
    controls: { matchers: { color: /(background|color)$/i } },
    // Serious a11y violations fail the Vitest story run.
    a11y: { test: "error" },
  },
  tags: ["autodocs"],
};

export default preview;
