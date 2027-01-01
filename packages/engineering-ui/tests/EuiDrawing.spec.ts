// SPDX-License-Identifier: MIT
import { describe, expect, it } from "vitest";
import EuiDrawing from "../src/drawing/EuiDrawing.vue";
import { section } from "../stories/fixtures/drawing";
import { mountEui } from "./helpers";

describe("EuiDrawing", () => {
  it("draws the layers from back to front as one image with a description", () => {
    const wrapper = mountEui(EuiDrawing, { props: { drawing: section } });
    expect(wrapper.attributes("role")).toBe("img");
    expect(wrapper.attributes("aria-label")).toBe(section.description);
    expect(wrapper.attributes("viewBox")).toBe("0 0 300 150");
    const other = { ...section, layers: [{ ...section.layers[0]!, tone: "area-3" as const }] };
    expect(
      mountEui(EuiDrawing, { props: { drawing: other } })
        .get("g")
        .attributes("style"),
    ).toContain("--eui-area-3");
    const colors = wrapper.findAll("g").map((group) => group.attributes("style"));
    expect(colors[0]).toContain("--eui-area-1");
    expect(colors[3]).toContain("--eui-chart-1");
    expect(colors[6]).toContain("--eui-text)");
  });

  it("fills areas and draws lines, with dashes where given", () => {
    const wrapper = mountEui(EuiDrawing, { props: { drawing: section } });
    const paths = wrapper.findAll("path");
    expect(paths[0]!.attributes()).toMatchObject({ fill: "currentColor", stroke: "none" });
    expect(paths[2]!.attributes()).toMatchObject({ fill: "none", stroke: "currentColor" });
    expect(paths[2]!.attributes("stroke-dasharray")).toBeUndefined();
    expect(paths[3]!.attributes("stroke-dasharray")).toBe("4 3");
  });

  it("shows markup in a text as text, and an unknown tone in the text colour", () => {
    const text = "<b onclick='x()'>1</b>";
    const drawing = {
      ...section,
      layers: [{ kind: "text" as const, tone: "url(#x)", lines: [{ text, x: 0, y: 10, size: 9 }] }],
    };
    const wrapper = mountEui(EuiDrawing, { props: { drawing } });
    expect(wrapper.find("b").exists()).toBe(false);
    expect(wrapper.get("text").text()).toBe(text);
    expect(wrapper.get("g").attributes("style")).toContain("--eui-text)");
  });
});
