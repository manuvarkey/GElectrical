// SPDX-License-Identifier: GPL-3.0-or-later
// Shell composition and document workflows against a scripted backend
// transport (the real backend is exercised by the Playwright workflows in e2e/).
import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { Quasar } from "quasar";
import App from "./App.vue";
import { BackendClient } from "./services/backend";
import type { Transport } from "./services/transport";
import type { BackendEvent, BackendScene, McpStatus, ProjectState } from "./services/types";
import { aiChange } from "./composables/useWorkspace";
import { useDialogs } from "./composables/useDialogs";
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

/** report.definition of a report with one section. */
const REPORT = {
  definition: {
    schema_version: 1,
    title: "First",
    reference: "",
    revision: "",
    issue_date: "",
    paper: "A4",
    font: "",
    graph_font: "",
    sections: [{ id: "summary", kind: "summary", title: "", enabled: true, orientation: "" }],
  },
  defaults: {},
  warning: "",
  kinds: [{ kind: "summary", label: "Summary", default_title: "Summary", options: [], tables: [] }],
  templates: {},
  default_font: "Sans 10",
  default_graph_font: "Sans 8",
  font_families: [],
  font_sizes: [6, 24],
  papers: ["A4"],
  orientations: [],
  limits: { sections: 10, signatures: 4 },
};

function analysed(stale = false): ProjectState {
  const analysis = { job: "a1", revision: 0, stale, completed: true, error: null, rules_checked: false };
  return { ...projectState("main"), analysis: analysis as unknown as ProjectState["analysis"] };
}

class FakeTransport implements Transport {
  readonly kind = "bridge" as const;
  readonly calls: { method: string; params?: Record<string, unknown>; session?: string }[] = [];
  openWarning: string | null = null;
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
  report = structuredClone(REPORT);
  previews = new Map<string, unknown>();
  /** Message of a report definition the backend refuses. */
  reject = "";

  /** Reports the present state of a session, as after a command. */
  changed(session: string) {
    const { revision, dirty } = this.states.get(session)!;
    this.emit({
      event: "changed",
      session,
      revision,
      changes: [{ kind: "project" }],
      source: "desktop",
      dirty,
    } as never);
  }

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
        return { ...opened, warning: this.openWarning };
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
      case "report.definition":
        return this.report;
      case "report.set_definition": {
        if (this.reject) throw { code: "VALIDATION_ERROR", message: this.reject };
        this.report = { ...this.report, definition: params?.definition as typeof REPORT.definition };
        const revision = state!.revision + 1;
        this.states.set(session!, {
          ...state!,
          revision,
          analysis: state!.analysis && { ...state!.analysis, revision },
        });
        this.changed(session!);
        return { value: this.report, changes: [], label: "Update report settings", revision, preview: false };
      }
      case "report.preview": {
        const job = `preview-${this.next++}`;
        const results = !!state!.analysis && !state!.analysis.stale;
        this.previews.set(job, { html: `<p>${this.report.definition.title} r${state!.revision}</p>`, results });
        // Finished before the answer arrives, as a short job can be
        this.emit({
          event: "job_finished",
          session: session!,
          job,
          kind: "report_preview",
          status: "finished",
        } as never);
        return { job, status: "queued" };
      }
      case "analysis.settings": {
        const values = { diagnostics: true, powerflow: true, pf_method: "Power flow", three_phase: false };
        return { values: { ...values, sc_sym: true, sc_gf: true }, pf_methods: ["Power flow"] };
      }
      case "analysis.start": {
        this.states.set(session!, { ...state!, analysis: analysed().analysis });
        // Ends with the two events that the backend sends, one directly after the other
        setTimeout(() => {
          const changes = [{ kind: "analysis" }];
          this.emit({ event: "changed", session, revision: 0, changes, source: "desktop", dirty: false } as never);
          this.emit({ event: "job_finished", session, job: "a1", kind: "analysis", status: "finished" } as never);
        });
        return { job: "a1", status: "queued" };
      }
      case "analysis.job":
        return { job: params?.job, status: "finished", result: this.previews.get(String(params?.job)) };
      case "analysis.results":
        return { summary: state!.analysis, elements: {}, nodes: [], diagnostics: [], rules: null };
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

async function openPlant(wrapper: ReturnType<typeof mount>) {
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
}

afterEach(() => {
  wrapper?.unmount();
  wrapper = null;
  // Shared by every mounted shell: a dialog left open would take the focus of the next test
  useDialogs().state.connect = false;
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
    await openPlant(wrapper);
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

  it("keeps the warning about stored trip curves until the user closes it", async () => {
    const { wrapper, transport } = await mountApp();
    transport.openWarning = "The trip curve stored for Q1 differs from the library.";
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      await openPlant(wrapper);
      vi.advanceTimersByTime(60_000);
      await wrapper.vm.$nextTick();
      expect(notices(wrapper)).not.toContain("Project opened");
      expect(notices(wrapper)).toContain("The trip curve stored for Q1 differs");
    } finally {
      vi.useRealTimers();
    }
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
      expect.arrayContaining(["new", "open", "save", "save-as", "close-project", "export-report-pdf", "about"]),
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

  it("holds a command back until a running undo has given its revision", async () => {
    const transport = new FakeTransport();
    transport.states.set("main", projectState("main", null, true));
    const { wrapper } = await mountApp(transport);
    // The reply of undo comes late, and the event with the new revision not at all
    let reply = (_: unknown) => {};
    const answer = transport.request.bind(transport);
    vi.spyOn(transport, "request").mockImplementation(((method: string, ...rest: [never, never]) =>
      method === "history.undo" ? new Promise((resolve) => (reply = resolve)) : answer(method, ...rest)) as never);
    const at = { button: 0, clientX: 5, clientY: 5 };
    await wrapper.get('[data-id="load-1"]').trigger("pointerdown", at);
    await wrapper.get('[data-testid="schematic"]').trigger("pointerup", at);
    await flushPromises();
    await wrapper.get('[data-command="undo"]').trigger("click");
    const input = wrapper.get('[data-field="sn_kva"] input');
    await input.setValue("125");
    await input.trigger("keydown", { key: "Enter" });
    await flushPromises();
    const edits = () => transport.calls.filter((c) => c.method === "drawing.set_fields");
    expect(edits()).toHaveLength(0);
    reply({ revision: 7 });
    await flushPromises();
    expect(edits().map((c) => c.params?.if_revision)).toEqual([7]);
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

describe("Report tab", () => {
  async function openReport(state = analysed()) {
    const transport = new FakeTransport();
    transport.states.set("main", state);
    const app = await mountApp(transport);
    await showTab(app.wrapper, "Report");
    return app;
  }
  const page = () => document.querySelector('[data-testid="report-preview"]')?.getAttribute("srcdoc") ?? "";
  const banner = () => document.querySelector('[data-testid="report-banner"]')?.textContent ?? "";
  const count = (transport: FakeTransport, method: string) =>
    transport.calls.filter((call) => call.method === method).length;

  /** Commands of the open ribbon tab, in order; `blocked`: only the disabled ones. */
  const commands = (wrapper: ReturnType<typeof mount>, blocked = false) =>
    wrapper
      .findAll(".eui-ribbon__toolbar [data-command]")
      .filter((item) => !blocked || item.attributes("disabled") !== undefined)
      .map((item) => item.attributes("data-command"));

  it("shows the preview and the report settings in place of the drawing", async () => {
    const { wrapper } = await openReport();
    await vi.waitFor(() => expect(page()).toContain("First r0"));
    expect(wrapper.find('[data-testid="schematic"]').exists()).toBe(false);
    expect(wrapper.find('[aria-label="Inspector"].eui-workspace__panel').exists()).toBe(false);
    expect(wrapper.find('[data-testid="report-settings"]').exists()).toBe(true);
    expect(banner()).toBe("");
    // The report export is the first and main command; the analysis is run from the Analysis tab
    expect(commands(wrapper)).toEqual([
      "export-report-pdf",
      "export-report-html",
      "toggle-report-settings",
      "refresh-report",
      "export-network-graph",
      "export-earth-graph",
      "export-network",
      "export-drawing",
      "print",
      "export-all",
    ]);
    expect(wrapper.findAll(".eui-ribbon__command--primary")).toHaveLength(1);
    expect(commands(wrapper, true)).toEqual([]);
    await showTab(wrapper, "Home");
    expect(wrapper.find('[data-testid="schematic"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="report-settings"]').exists()).toBe(false);
  });

  it("keeps the last preview and blocks the report exports while the results are out of date", async () => {
    const { wrapper, transport } = await openReport();
    await vi.waitFor(() => expect(page()).toContain("First r0"));
    transport.states.set("main", { ...analysed(true), revision: 1, dirty: true });
    transport.changed("main");
    await vi.waitFor(() => expect(banner()).toContain("Results changed since the last run."));
    await vi.waitFor(() => expect(wrapper.get('[aria-label="Report preview"]').attributes("aria-busy")).toBe("false"));
    expect(page()).toContain("First r0");
    expect(count(transport, "report.preview")).toBe(1);
    // The last preview cannot be made again either
    expect(commands(wrapper, true)).toEqual([
      "export-report-pdf",
      "export-report-html",
      "refresh-report",
      "export-network-graph",
      "export-earth-graph",
      "export-network",
      "export-all",
    ]);
    // A new analysis brings a new preview
    const next = analysed();
    transport.states.set("main", { ...next, revision: 2, analysis: { ...next.analysis!, job: "a2", revision: 2 } });
    transport.changed("main");
    await vi.waitFor(() => expect(page()).toContain("First r2"));
    expect(banner()).toBe("");
  });

  it("previews a project without results, with a banner", async () => {
    await openReport(projectState("main"));
    await vi.waitFor(() => expect(page()).toContain("First r0"));
    expect(banner()).toContain("No analysis results.");
  });

  it("stores the settings after a pause and updates the preview", async () => {
    const { wrapper, transport } = await openReport();
    await vi.waitFor(() => expect(page()).toContain("First r0"));
    const title = wrapper.get<HTMLInputElement>('[data-testid="report-title"]');
    await title.setValue("Sec");
    await title.setValue("Second");
    await vi.waitFor(() => expect(page()).toContain("Second r1"), { timeout: 3000 });
    expect(count(transport, "report.set_definition")).toBe(1);
    // A change made elsewhere (undo) shows in the form
    transport.report = structuredClone(REPORT);
    transport.states.set("main", { ...analysed(), revision: 2 });
    transport.changed("main");
    await vi.waitFor(() => expect(title.element.value).toBe("First"));
    expect(count(transport, "report.set_definition")).toBe(1);
  });

  it("stores a pending edit before a command that uses the settings, and stops when it is refused", async () => {
    const { wrapper, transport } = await openReport();
    await vi.waitFor(() => expect(page()).toContain("First r0"));
    transport.states.set("main", { ...transport.states.get("main")!, path: "/projects/plant.gepro" });
    transport.changed("main");
    await flushPromises();
    transport.reject = "Invalid title.";
    await wrapper.get('[data-testid="report-title"]').setValue("Bad");
    await wrapper.get('.eui-header-bar [data-command="save"]').trigger("click");
    await flushPromises();
    expect(count(transport, "project.save")).toBe(0);
    expect(notices(wrapper)).toContain("Report settings not stored");
    expect(wrapper.get('[data-testid="report-settings"]').text()).toContain("Invalid title.");
    transport.reject = "";
    await wrapper.get('[data-testid="report-title"]').setValue("Good");
    await wrapper.get('.eui-header-bar [data-command="save"]').trigger("click");
    await flushPromises();
    const methods = transport.calls.map((call) => call.method);
    expect(methods.lastIndexOf("report.set_definition")).toBeLessThan(methods.indexOf("project.save"));
    expect(transport.report.definition.title).toBe("Good");
  });
});

describe("Reload after an analysis", () => {
  async function analyse(wrapper: ReturnType<typeof mount>) {
    await wrapper.get('.eui-header-bar [data-command="analyse"]').trigger("click");
    await flushPromises();
    document.querySelector<HTMLElement>('[data-testid="analysis-run"]')!.click();
    await new Promise((resolve) => setTimeout(resolve, 20));
    await flushPromises();
  }

  async function showSheet(wrapper: ReturnType<typeof mount>, name: string) {
    const tabs = wrapper.findAll('nav[aria-label="Sheets"] button');
    await tabs.find((tab) => tab.text().includes(name))!.trigger("click");
    await flushPromises();
  }

  it("loads a sheet seen before again, and the state only once", async () => {
    const transport = new FakeTransport();
    const sheets = [
      { uid: "supply", name: "Supply", sheet_no: "1" },
      { uid: "board", name: "Board", sheet_no: "2" },
    ];
    transport.states.set("main", { ...projectState("main"), sheets });
    const { wrapper } = await mountApp(transport);
    await showSheet(wrapper, "Board");
    await showSheet(wrapper, "Supply");
    const editor = wrapper.get('[data-testid="schematic"]').element;

    transport.calls.length = 0;
    await analyse(wrapper);
    expect(notices(wrapper)).toContain("Analysis finished");
    expect(transport.calls.filter((call) => call.method === "project.state")).toHaveLength(1);
    // The editor stays, with its view and focus
    expect(wrapper.get('[data-testid="schematic"]').element).toBe(editor);

    await showSheet(wrapper, "Board");
    const scenes = transport.calls.filter((call) => call.method === "drawing.scene");
    expect(scenes.map((call) => call.params?.sheet)).toEqual(["supply", "board"]);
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
