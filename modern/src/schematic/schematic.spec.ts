// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { elementName } from "./tools";
import SceneLayers from "./svg/SceneLayers.vue";
import type { Layer } from "./types";

describe("elementName", () => {
  it("names an element by its type and first labels", () => {
    expect(elementName("element_circuitbreaker", ["Q1", "63A", "TPN"])).toBe("circuitbreaker: Q1, 63A");
  });
});

describe("SceneLayers", () => {
  it("renders paths with tone and width classes and label lines at their measured width", () => {
    const layers: Layer[] = [
      {
        kind: "schem",
        tone: "normal",
        items: [
          { d: "M 0 0 L 0 16", fill: false, dash: [4, 2], width: "thin" },
          { d: "M 0 0 L 8 0 Z", fill: true, dash: [], width: "normal" },
        ],
      },
      { kind: "text", tone: "inactive", lines: [{ text: "A1-Q1", x: 8, y: 8, size: 9, bold: false, width: 30 }] },
    ];
    const wrapper = mount(SceneLayers, { props: { layers }, attachTo: document.body });
    const [line, area] = wrapper.findAll("path");
    expect(wrapper.find("g").classes()).toContain("sch-tone-normal");
    expect(line!.classes()).toEqual(["sch-stroke", "sch-w-thin"]);
    expect(line!.attributes("stroke-dasharray")).toBe("4 2");
    expect(area!.classes()).toEqual(["sch-fill"]);
    expect(wrapper.find("text").text()).toBe("A1-Q1");
    expect(wrapper.find("text").element.getAttribute("textLength")).toBe("30");
    wrapper.unmount();
  });
});
