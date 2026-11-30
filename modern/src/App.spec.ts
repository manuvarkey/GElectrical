// SPDX-License-Identifier: GPL-3.0-or-later
// Shell composition and document workflows against a scripted backend
// transport (the real backend is exercised by the Playwright workflows in e2e/).
import { afterEach, describe, expect, it } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { Quasar } from "quasar";
import App from "./App.vue";
import { BackendClient } from "./services/backend";
import type { Transport } from "./services/transport";
import type { BackendEvent, BackendScene, ProjectState } from "./services/types";

function projectState(session: string, path: string | null = null, dirty = false): ProjectState {
  return {
    session,
    path,
    revision: dirty ? 1 : 0,
    dirty,
    history: {
      can_undo: dirty,
      can_redo: false,
      undo_text: "",
      redo_text: "",
      undo_count: dirty ? 1 : 0,
      redo_count: 0,
    },
    sheets: [{ uid: `${session}-sheet`, name: "Main", sheet_no: "1" }],
    analysis: null,
  };
}

function scene(sheet: string): BackendScene {
  return {
    version: 1,
    id: sheet,
    name: "Main",
    width: 400,
    height: 300,
    grid: 16,
    frame: [],
    elements: [
      {
        id: "load-1",
        code: "element_load",
        x: 100,
        y: 100,
        orientation: "vertical",
        transform: "translate(100 100)",
        ports: [[100, 100]],
        bbox: [90, 100, 20, 40],
        layers: [{ kind: "text", tone: "normal", lines: [{ text: "X1", x: 0, y: 0, size: 10, bold: false }] }],
      },
    ],
    junctions: [],
    stroke_widths: { thin: 1, normal: 1.5, thick: 2, thicker: 3 },
    overlay: null,
  };
}

class FakeTransport implements Transport {
  readonly kind = "bridge" as const;
  readonly calls: { method: string; params?: Record<string, unknown>; session?: string }[] = [];
  states = new Map<string, ProjectState>([["main", projectState("main")]]);
  listeners = new Set<(event: BackendEvent) => void>();
  private next = 1;

  async request(method: string, params: Record<string, unknown> | undefined, session?: string) {
    this.calls.push({ method, params, session });
    const state = session ? this.states.get(session) : undefined;
    switch (method) {
      case "runtime.info":
        return { name: "GElectrical backend", version: "test", protocol: 1 };
      case "session.list":
        return { sessions: [...this.states.values()], active: "main" };
      case "session.create": {
        const created = projectState(`s-${this.next++}`);
        this.states.set(created.session, created);
        return created;
      }
      case "session.activate":
        return { active: params?.session };
      case "session.close":
        this.states.delete(String(params?.session));
        return { active: null };
      case "project.state":
        return state;
      case "project.open": {
        const opened = projectState(session!, String(params?.path));
        this.states.set(session!, opened);
        return opened;
      }
      case "drawing.scene":
        return scene(String(params?.sheet));
      case "drawing.element":
        return {
          uid: "load-1",
          code: "element_load",
          name: "Load",
          sheet_uid: "main-sheet",
          fields: { ref: "X1", sn_kva: 100 },
          field_schema: [
            { code: "ref", type: "str", caption: "Reference" },
            { code: "sn_kva", type: "float", caption: "Rating", unit: "kVA", decimal: 1 },
          ],
          field_state: {},
        };
      case "recent.list":
        return [];
      case "settings.get":
        return {
          pages: { Interface: { fields: [], values: { advanced_mode: false } } },
          library_dir: "/user/database",
          font_warnings: [],
          drawing_font: { family: "osifont", size: 7 },
        };
      case "loadprofiles.get":
        return {};
      case "catalog.element_types":
        return {
          groups: ["Loads"],
          types: [
            {
              code: "element_load",
              name: "Load 3ph",
              group: "Loads",
              icon: null,
              tooltip: "",
              advanced: false,
              ports: [],
              fields: [],
            },
          ],
        };
      case "catalog.icons":
        return {};
      case "drawing.sheet":
        return {
          uid: String(params?.sheet),
          index: 0,
          name: "Sheet 1",
          sheet_no: "1",
          fields: { name: "Sheet 1" },
          field_schema: [{ code: "name", type: "str", caption: "Sheet Name" }],
          elements: [],
        };
      case "drawing.set_fields":
        return { value: { uids: params?.uids }, changes: [], label: "Modify", revision: 1, preview: false };
      default:
        throw { code: "NOT_FOUND", message: `No ${method}` };
    }
  }

  onEvent(listener: (event: BackendEvent) => void) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  onExit() {
    return () => undefined;
  }
}

let wrapper: ReturnType<typeof mount> | null = null;

async function mountApp(transport = new FakeTransport()) {
  const host = document.createElement("div");
  document.body.append(host);
  wrapper = mount(App, {
    attachTo: host,
    props: { client: new BackendClient(transport) },
    global: { plugins: [[Quasar, {}]] },
  });
  await flushPromises();
  await flushPromises();
  return { wrapper, transport };
}

afterEach(() => {
  wrapper?.unmount();
  wrapper = null;
  document.body.innerHTML = "";
});

describe("App shell", () => {
  it("adopts the backend session and shows its sheet, inspector, messages and status", async () => {
    const { wrapper } = await mountApp();
    expect(wrapper.find('[role="tablist"][aria-label="GElectrical ribbon"]').exists()).toBe(true);
    expect(wrapper.find('nav[aria-label="Open projects"]').text()).toContain("Untitled");
    expect(wrapper.find('nav[aria-label="Sheets"]').text()).toContain("Main");
    expect(wrapper.find('[data-testid="schematic"]').attributes("aria-label")).toContain("1 elements");
    expect(wrapper.find('section[aria-label="Messages"]').text()).toContain("No analysis results");
    expect(wrapper.find('footer[aria-label="Status bar"]').text()).toContain("Nothing selected");
    expect(document.title).toBe("Untitled – GElectrical");
  });

  it("selects an element and edits its properties through drawing.set_fields", async () => {
    const { wrapper, transport } = await mountApp();
    const element = wrapper.find('[data-id="load-1"]');
    await element.trigger("pointerdown", { button: 0, clientX: 5, clientY: 5 });
    await wrapper.find('[data-testid="schematic"]').trigger("pointerup", { button: 0, clientX: 5, clientY: 5 });
    await flushPromises();
    expect(wrapper.find('footer[aria-label="Status bar"]').text()).toContain("1 selected");
    expect(wrapper.find('section[aria-label="Properties of Load X1"]').exists()).toBe(true);
    const input = wrapper.find('[data-field="sn_kva"] input');
    expect(input.attributes("readonly")).toBeUndefined();
    await input.setValue("125");
    await input.trigger("keydown", { key: "Enter" });
    await flushPromises();
    expect(transport.calls.find((c) => c.method === "drawing.set_fields")).toMatchObject({
      session: "main",
      params: { uids: ["load-1"], values: { sn_kva: "125" }, if_revision: 0 },
    });
  });

  it("shows the element palette and the sheet properties when nothing is selected", async () => {
    const { wrapper } = await mountApp();
    expect(wrapper.find('.palette__item[data-code="element_load"]').text()).toContain("Load 3ph");
    expect(wrapper.find('section[aria-label="Properties of sheet Sheet 1"]').exists()).toBe(true);
  });

  it("opens a project through the path prompt into the untouched document", async () => {
    const { wrapper, transport } = await mountApp();
    await wrapper.get('[data-command="open"]').trigger("click");
    await flushPromises();
    const browse = [...document.querySelectorAll("button")].find((b) => b.textContent?.includes("Other projects"));
    browse!.click();
    await flushPromises();
    const input = document.querySelector<HTMLInputElement>('[data-testid="path-input"]')!;
    input.value = "/projects/plant.gepro";
    input.dispatchEvent(new Event("input"));
    await flushPromises();
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    await flushPromises();
    await flushPromises();
    expect(transport.calls.find((c) => c.method === "project.open")).toMatchObject({
      session: "main",
      params: { path: "/projects/plant.gepro" },
    });
    expect(transport.calls.some((c) => c.method === "session.create")).toBe(false);
    expect(document.title).toBe("plant.gepro – GElectrical");
  });

  it("asks before closing a document with unsaved changes", async () => {
    const transport = new FakeTransport();
    transport.states.set("main", projectState("main", "/projects/plant.gepro", true));
    const { wrapper } = await mountApp(transport);
    expect(document.title).toBe("*plant.gepro – GElectrical");
    await wrapper.find('nav[aria-label="Open projects"] .eui-rail__close').trigger("click");
    await flushPromises();
    expect(document.body.textContent).toContain("Save the changes to “plant” before closing?");
    document.querySelector<HTMLButtonElement>('[data-testid="discard"]')!.click();
    await flushPromises();
    await flushPromises();
    expect(transport.calls.some((c) => c.method === "session.close" && c.params?.session === "main")).toBe(true);
    // The last document closed: a new one replaces it
    expect(transport.calls.some((c) => c.method === "session.create")).toBe(true);
  });
});
