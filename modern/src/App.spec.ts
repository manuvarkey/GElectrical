// SPDX-License-Identifier: GPL-3.0-or-later
// Shell composition and document workflows against a scripted backend
// transport (the real backend is exercised by the Playwright workflows in e2e/).
import { afterEach, describe, expect, it } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { Quasar } from "quasar";
import App from "./App.vue";
import { BackendClient } from "./services/backend";
import type { Transport } from "./services/transport";
import type { BackendEvent, BackendScene, McpStatus, ProjectState } from "./services/types";
import { aiChange } from "./composables/useWorkspace";
import { clientConfig } from "./composables/useMcp";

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
  mcp: McpStatus = {
    running: false,
    enabled: false,
    port: 8766,
    url: "http://127.0.0.1:8766/mcp",
    access: "read",
    token: "t".repeat(43),
    requests: 0,
    last_tool: "",
    last_activity: null,
    error: null,
    skill_library: "generic",
    skills: {
      libraries: [],
      active_library: "generic",
      requested_library: "generic",
      user_directory: null,
      issues: [],
    },
    tools: [],
  };
  private next = 1;

  emit(event: BackendEvent) {
    for (const listener of this.listeners) listener(event);
  }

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
      case "history.undo":
      case "history.redo":
        return { label: "Move element(s)" };
      case "drawing.set_fields":
        return { value: { uids: params?.uids }, changes: [], label: "Modify", revision: 1, preview: false };
      case "mcp.status":
        return this.mcp;
      case "mcp.configure":
        this.mcp = { ...this.mcp, ...(params?.values as object) };
        return this.mcp;
      case "mcp.start":
        this.mcp = { ...this.mcp, running: true };
        return this.mcp;
      case "mcp.stop":
        this.mcp = { ...this.mcp, running: false };
        return this.mcp;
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

async function showTab(wrapper: ReturnType<typeof mount>, label: string) {
  const tab = wrapper.findAll('[role="tab"]').find((t) => t.text() === label)!;
  await tab.trigger("click");
  await flushPromises();
}

function notices(wrapper: ReturnType<typeof mount>): string {
  return wrapper.get('section[aria-label="Notifications"]').text();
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
    // A18: the legacy infobar's "Project successfully opened"
    expect(notices(wrapper)).toContain("Project opened");
    expect(notices(wrapper)).toContain("/projects/plant.gepro");
  });

  it("has a header bar with the application menu, common actions and the project title", async () => {
    const { wrapper } = await mountApp();
    const header = wrapper.get(".eui-header-bar");
    expect(header.text()).toContain("Untitled");
    for (const command of ["new", "open", "save", "undo", "redo", "analyse", "toggle-theme", "shortcuts"]) {
      expect(header.find(`[data-command="${command}"]`).exists()).toBe(true);
    }
    // File and help commands moved from the ribbon to the header bar and the application menu
    expect(wrapper.find('.eui-ribbon [data-command="save"]').exists()).toBe(false);
    expect(wrapper.findAll('[role="tab"]').some((tab) => tab.text() === "Help")).toBe(false);
    await header.get('[aria-haspopup="menu"]').trigger("click");
    await flushPromises();
    const items = [...document.querySelectorAll<HTMLElement>('[role="menu"] [data-menu-command]')];
    expect(items.map((item) => item.dataset.menuCommand)).toEqual(
      expect.arrayContaining(["new", "open", "save", "save-as", "close-project", "export-drawing", "about"]),
    );
    items.find((item) => item.dataset.menuCommand === "about")!.click();
    await flushPromises();
    expect(document.querySelector('[role="menu"]')).toBeNull();
    expect(document.body.textContent).toContain("About GElectrical");
  });

  it("shows and hides the side and bottom panels from the View tab (A21)", async () => {
    const { wrapper } = await mountApp();
    await showTab(wrapper, "View");
    const panels = [
      ["toggle-left", "Elements and sheets"],
      ["toggle-right", "Inspector"],
      ["toggle-bottom", "Messages"],
    ] as const;
    for (const [command, label] of panels) {
      const button = () => wrapper.get(`.eui-ribbon [data-command="${command}"]`);
      const headerButton = () => wrapper.get(`.eui-header-bar [data-command="${command}"]`);
      const panel = () => wrapper.find(`[aria-label="${label}"].eui-workspace__panel`);
      expect(button().attributes("aria-pressed")).toBe("true");
      expect(panel().exists()).toBe(true);
      await button().trigger("click");
      await flushPromises();
      expect(button().attributes("aria-pressed")).toBe("false");
      expect(panel().exists()).toBe(false);
      // The header bar's View group shows the same state
      expect(headerButton().attributes("aria-pressed")).toBe("false");
      await button().trigger("click");
      await flushPromises();
      expect(button().attributes("aria-pressed")).toBe("true");
      expect(panel().exists()).toBe(true);
      // and toggles the panel too
      await headerButton().trigger("click");
      await flushPromises();
      expect(panel().exists()).toBe(false);
      await headerButton().trigger("click");
      await flushPromises();
      expect(panel().exists()).toBe(true);
    }
  });

  it("reports the undone step in the notifications (A18)", async () => {
    const transport = new FakeTransport();
    const state = projectState("main", null, true);
    state.history = { ...state.history, undo_text: "Undo Move element(s)" };
    transport.states.set("main", state);
    const { wrapper } = await mountApp(transport);
    await wrapper.get('[data-command="undo"]').trigger("click");
    await flushPromises();
    expect(transport.calls.some((c) => c.method === "history.undo" && c.session === "main")).toBe(true);
    expect(notices(wrapper)).toContain("Undo Move element(s)");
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

  it("controls the MCP server from the Assistant tab and the MCP page of the program settings", async () => {
    const { wrapper, transport } = await mountApp();
    await showTab(wrapper, "Assistant");
    const toggle = wrapper.get('[data-command="mcp-toggle"]');
    expect(toggle.attributes("disabled")).toBeUndefined();
    expect(wrapper.get('[data-command="mcp-status"]').text()).toContain("Turned off");
    // Off by default: starting opens the MCP page of the program settings
    await toggle.trigger("click");
    await flushPromises();
    expect(transport.calls.some((c) => c.method === "mcp.start")).toBe(false);
    expect(document.querySelector('[data-testid="mcp-panel"]')).not.toBeNull();
    expect(document.body.textContent).toContain("Enable the MCP server");
    document.querySelector<HTMLInputElement>('[data-testid="mcp-enabled"]')!.click();
    await flushPromises();
    document.querySelector<HTMLButtonElement>('[data-testid="pages-apply"]')!.click();
    await flushPromises();
    expect(transport.calls.find((c) => c.method === "mcp.configure")?.params).toEqual({ values: { enabled: true } });
    expect(wrapper.get('[data-command="mcp-status"]').text()).toContain("Stopped");
    // Start/stop sits left of the status; access toggles while stopped
    const ids = wrapper.findAll(".eui-ribbon [data-command]").map((item) => item.attributes("data-command"));
    expect(ids.indexOf("mcp-toggle")).toBeLessThan(ids.indexOf("mcp-status"));
    expect(ids.indexOf("mcp-status")).toBeLessThan(ids.indexOf("mcp-access"));
    expect(wrapper.get('[data-command="mcp-access"]').text()).toContain("Read only");
    await wrapper.get('[data-command="mcp-access"]').trigger("click");
    await flushPromises();
    expect(transport.mcp.access).toBe("read-write");
    expect(wrapper.get('[data-command="mcp-access"]').text()).toContain("Read and write");
    await wrapper.get('[data-command="mcp-access"]').trigger("click");
    await flushPromises();
    expect(transport.mcp.access).toBe("read");
    // Connect: how-to and snippets with the token masked
    await wrapper.get('[data-command="mcp-connect"]').trigger("click");
    await flushPromises();
    const snippet = document.querySelector('[data-testid="connect-snippet"]')!;
    expect(snippet.textContent).toContain("claude mcp add --transport http gelectrical");
    expect(snippet.textContent).not.toContain(transport.mcp.token as string);
    document.querySelector<HTMLButtonElement>('[data-testid="connect-tab-json"]')!.click();
    await flushPromises();
    expect(document.querySelector('[data-testid="connect-snippet"]')!.textContent).toContain("mcpServers");
    document.querySelector<HTMLButtonElement>('.eui-dialog [aria-label="Close dialog"]')!.click();
    await flushPromises();
    await wrapper.get('[data-command="mcp-toggle"]').trigger("click");
    await flushPromises();
    expect(transport.mcp.running).toBe(true);
    const state = wrapper.get('[data-command="mcp-status"]');
    expect(state.text()).toContain("Running");
    expect(state.text()).toContain("Read only");
    expect(state.text()).toContain("0 requests");
    expect(state.find("button").exists()).toBe(false);
    // Events update the status without the token
    const { token: _token, ...status } = transport.mcp;
    transport.emit({ event: "mcp_status", ...status, requests: 3, last_tool: "get_state" });
    await flushPromises();
    expect(wrapper.get('[data-command="mcp-status"]').text()).toContain("3 requests");
    expect(wrapper.find('footer[aria-label="Status bar"]').text()).toContain("MCP read only · 3");
  });

  it("lists AI changes from MCP commands and selects their elements", async () => {
    const { wrapper, transport } = await mountApp();
    transport.emit({
      event: "changed",
      session: "main",
      revision: 1,
      changes: [{ kind: "element_added", uids: ["load-1"] }],
      source: "mcp",
      dirty: true,
      label: "AI: Edit drawing (2 operations)",
    });
    await flushPromises();
    await showTab(wrapper, "Assistant");
    expect(wrapper.get('[data-command="ai-changes"]').text()).toContain("AI changes (1)");
    await wrapper.get('[data-command="ai-changes"]').trigger("click");
    await flushPromises();
    const panel = wrapper.get('section[aria-label="AI changes"]');
    expect(panel.text()).toContain("AI: Edit drawing (2 operations)");
    await panel.get(".ai-changes__item").trigger("click");
    await flushPromises();
    expect(wrapper.find('footer[aria-label="Status bar"]').text()).toContain("1 selected");
    await panel.get('[data-testid="ai-review"]').trigger("click");
    await flushPromises();
    expect(panel.text()).toContain("No AI changes to review");
  });
});

describe("MCP helpers", () => {
  it("ignores desktop changes and analysis-only events", () => {
    const base = { event: "changed" as const, session: "s", revision: 2, dirty: true };
    expect(aiChange({ ...base, source: "desktop", changes: [{ kind: "element", uids: ["a"] }] })).toBeNull();
    expect(aiChange({ ...base, source: "mcp", changes: [{ kind: "analysis" }] })).toBeNull();
    const change = aiChange({
      ...base,
      source: "mcp",
      changes: [
        { kind: "element", uids: ["a"] },
        { kind: "element_removed", uids: ["b", "c"] },
      ],
    })!;
    expect(change).toMatchObject({ revision: 2, label: "AI: Changed the project", uids: ["a"], removed: 2 });
  });

  it("writes the client configuration with the bearer token", () => {
    const config = JSON.parse(clientConfig({ url: "http://127.0.0.1:8766/mcp", token: "abc" }));
    expect(config.mcpServers.gelectrical).toEqual({
      type: "http",
      url: "http://127.0.0.1:8766/mcp",
      headers: { Authorization: "Bearer abc" },
    });
  });
});
