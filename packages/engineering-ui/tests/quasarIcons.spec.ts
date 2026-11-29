// SPDX-License-Identifier: MIT
import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { QIcon, Quasar } from "quasar";
import { bindQuasarIcons, euiQuasarIconMapFn } from "../src/theme";

describe("Quasar icon map", () => {
  it("maps the Material names used inside Quasar components to SVG paths", () => {
    expect(euiQuasarIconMapFn("arrow_drop_down")?.icon).toMatch(/^M.*\|0 0 24 24$/);
    expect(euiQuasarIconMapFn("chevron_left")?.icon).toMatch(/^M/);
    expect(euiQuasarIconMapFn("unknown_icon")).toBeUndefined();
  });

  it("renders mapped icons as SVG instead of ligature text", () => {
    const wrapper = mount(QIcon, {
      props: { name: "arrow_drop_down" },
      global: {
        plugins: [
          [Quasar, {}],
          {
            install(app: { config: { globalProperties: { $q: { iconMapFn: unknown } } } }) {
              bindQuasarIcons(app.config.globalProperties.$q);
            },
          },
        ],
      },
    });
    expect(wrapper.find("svg path").exists()).toBe(true);
    expect(wrapper.text()).not.toContain("arrow_drop_down");
  });
});
