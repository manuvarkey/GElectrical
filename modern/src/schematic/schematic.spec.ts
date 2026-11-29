// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import { StubBackend, junctionsOf, localToGlobal } from "./stubBackend";
import { elementName, keyAction, nextPort } from "./editing";
import { syntheticSheet } from "./synthetic";
import SceneLayers from "./svg/SceneLayers.vue";
import type { Catalog, SceneFixture } from "./types";
import sampleJson from "./fixtures/sample.json";
import catalogJson from "./fixtures/catalog.json";

const fixture = sampleJson as unknown as SceneFixture;
const catalog = catalogJson as unknown as Catalog;

function stub(): StubBackend {
  return new StubBackend(fixture.sheets, catalog);
}

describe("fixtures", () => {
  it("come from the scene exporter with integer port coordinates", () => {
    expect(fixture.sceneVersion).toBe(1);
    expect(fixture.sheets.map((s) => s.id)).toEqual(["s0", "s1"]);
    for (const element of fixture.sheets.flatMap((s) => s.elements)) {
      for (const [x, y] of element.ports) expect(Number.isInteger(x) && Number.isInteger(y)).toBe(true);
    }
    expect(catalog.types.length).toBeGreaterThan(25);
  });
});

describe("stub backend", () => {
  it("records commands and places the attachment port on the snapped point", () => {
    const backend = stub();
    const id = backend.insert("s0", "element_line_cable", 723, 318, "vertical", 1);
    expect(backend.commands).toEqual([
      {
        method: "drawing.insert",
        params: {
          sheet: "s0",
          code: "element_line_cable",
          x: 723,
          y: 318,
          orientation: "vertical",
          attachment_port: 1,
        },
      },
    ]);
    const element = backend.sheet("s0").elements.find((e) => e.id === id);
    expect(element?.ports[1]).toEqual([720, 320]);
    expect(element?.ports[0]).toEqual([720, 256]);
  });

  it("snaps to a nearby port before the grid", () => {
    const backend = stub();
    expect(backend.snap("s0", 291, 237)).toEqual([288, 240]);
    expect(backend.snap("s0", 1000, 1003)).toEqual([1008, 1008]);
  });

  it("rotates about the first port and keeps local ports", () => {
    const backend = stub();
    const id = backend.insert("s0", "element_line_cable", 720, 160, "vertical", 0);
    backend.rotate(id);
    const element = backend.sheet("s0").elements.find((e) => e.id === id);
    expect(element?.orientation).toBe("horizontal");
    expect(element?.ports).toEqual([
      [720, 160],
      [784, 160],
    ]);
    expect(element?.transform).toBe(`matrix(0 -1 1 0 ${element?.x} ${element?.y})`);
    backend.rotate(id);
    expect(backend.sheet("s0").elements.find((e) => e.id === id)?.ports[1]).toEqual([720, 224]);
  });

  it("moves, wires and deletes with new element objects", () => {
    const backend = stub();
    const before = backend.sheet("s0");
    backend.move(["s0e4"], 16, 0);
    const after = backend.sheet("s0");
    expect(after).not.toBe(before);
    expect(after.elements.find((e) => e.id === "s0e4")?.ports[0]).toEqual([304, 384]);
    const wire = backend.addWire("s0", [
      [304, 432],
      [304, 448],
      [289, 449],
    ]);
    expect(backend.sheet("s0").elements.find((e) => e.id === wire)?.points).toEqual([
      [304, 432],
      [304, 448],
      [288, 448],
    ]);
    backend.remove([wire, "s0e4"]);
    expect(backend.sheet("s0").elements.some((e) => e.id === wire || e.id === "s0e4")).toBe(false);
    expect(backend.commands.map((c) => c.method)).toEqual(["drawing.move", "drawing.add_wire", "drawing.delete"]);
  });

  it("finds junctions where three ports meet", () => {
    const base = fixture.sheets[0]?.elements[0];
    if (!base) throw new Error("fixture");
    const at = (id: string, ports: [number, number][]) => ({ ...base, id, ports });
    expect(
      junctionsOf([
        at("a", [[0, 0]]),
        at("b", [
          [0, 0],
          [1, 1],
        ]),
        at("c", [[0, 0]]),
      ]),
    ).toEqual([[0, 0]]);
  });

  it("converts local points like element.get_ports_global", () => {
    expect(localToGlobal(100, 200, "vertical", [8, 48])).toEqual([108, 248]);
    expect(localToGlobal(100, 200, "horizontal", [8, 48])).toEqual([148, 192]);
  });
});

describe("editing", () => {
  const key = (key: string, extra: Partial<KeyboardEventInit> = {}) => new KeyboardEvent("keydown", { key, ...extra });

  it("maps the legacy and keyboard-selection shortcuts", () => {
    expect(keyAction(key("r"), 16)).toBe("rotate");
    expect(keyAction(key("C"), 16)).toBe("cycle-port");
    expect(keyAction(key("Escape"), 16)).toBe("cancel");
    expect(keyAction(key("a", { ctrlKey: true }), 16)).toBe("select-all");
    expect(keyAction(key("Tab", { shiftKey: true }), 16)).toBe("previous-element");
    expect(keyAction(key("ArrowLeft"), 16)).toEqual({ move: [-16, 0] });
    expect(keyAction(key("x"), 16)).toBeNull();
  });

  it("cycles attachment ports and names elements", () => {
    expect(nextPort(1, 2)).toBe(0);
    expect(nextPort(0, 0)).toBe(0);
    expect(elementName("element_circuitbreaker", ["Q1", "63A", "TPN"])).toBe("circuitbreaker: Q1, 63A");
  });
});

describe("synthetic sheet", () => {
  it("has 1,000 elements and 2,000 wire segments", () => {
    const sheet = syntheticSheet(catalog);
    const wires = sheet.elements.filter((e) => e.code === "element_wire");
    expect(sheet.elements.length - wires.length).toBe(1000);
    const segments = wires.reduce((n, w) => n + (w.points?.length ?? 1) - 1, 0);
    expect(segments).toBe(2000);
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
