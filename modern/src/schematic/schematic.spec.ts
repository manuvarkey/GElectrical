// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { elementName } from "./editing";
import SceneLayers from "./svg/SceneLayers.vue";
import type { SceneFixture } from "./types";
import sampleJson from "./fixtures/sample.json";

const fixture = sampleJson as unknown as SceneFixture;

describe("elementName", () => {
  it("names an element by its type and first labels", () => {
    expect(elementName("element_circuitbreaker", ["Q1", "63A", "TPN"])).toBe("circuitbreaker: Q1, 63A");
  });
});

describe("SceneLayers", () => {
  it("renders paths with tone and width classes and label lines", () => {
    const element = fixture.sheets[0]?.elements.find((e) => e.code === "element_circuitbreaker");
    if (!element) throw new Error("fixture");
    const wrapper = mount(SceneLayers, { props: { layers: element.layers }, attachTo: document.body });
    expect(wrapper.findAll("path").length).toBeGreaterThan(2);
    expect(wrapper.find("path").classes()).toContain("sch-stroke");
    expect(wrapper.find("g").classes()).toContain("sch-tone-normal");
    expect(wrapper.findAll("text").map((t) => t.text())).toContain("A1-Q1");
    wrapper.unmount();
  });
});
