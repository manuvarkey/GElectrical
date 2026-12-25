// SPDX-License-Identifier: GPL-3.0-or-later
// Report tab (ADR 0083): the report settings of the active document and the
// last preview of every document. Python validates and stores the definition
// (one command, one undo entry) and renders the preview; this module collects
// the input, stores it after a pause in typing, and decides when a preview is
// asked for.
import { computed, ref, shallowReactive, shallowRef, watch, type Ref } from "vue";
import type { BackendEvent, ReportDefinition, ReportPreview, ReportSettings } from "../services/types";
import type { Notice, Workspace } from "./useWorkspace";

type JobFinished = Extract<BackendEvent, { event: "job_finished" }>;

/** Pause in editing (ms) after which the settings are stored. */
const STORE_DELAY = 500;
/** An edit reports several changes in a row; one preview is enough. */
const PREVIEW_DELAY = 200;

/** Results of the last analysis, as the report can use them. */
export type ReportResults = "current" | "stale" | "failed" | "none";

function copy<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function messageOf(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause);
}

/** `shown`: the Report tab is open. Nothing is loaded or rendered while it is not. */
export function createReport(workspace: Workspace, shown: Ref<boolean>, notify: (notice: Notice) => void) {
  const client = workspace.client;
  const active = workspace.active;

  // -- settings ----------------------------------------------------------------

  const settings = shallowRef<ReportSettings | null>(null);
  /** The definition as the form shows it; edits go here first. */
  const draft = ref<ReportDefinition | null>(null);
  const error = ref("");
  /** The user chose to replace settings that this version cannot read. */
  const replacing = ref(false);
  /** Document of the draft: a late edit goes to it, also after a switch to another one. */
  let session = "";
  /** The draft as last stored; a difference is an edit not stored yet. */
  const accepted = ref("");
  /** The backend's form of the stored definition; a difference is a change made elsewhere (undo, project settings). */
  let stored = "";
  let loads = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let storing: Promise<boolean> | null = null;

  const pending = computed(() => !!draft.value && JSON.stringify(draft.value) !== accepted.value);
  const locked = computed(() => !!settings.value?.warning && !replacing.value);

  function show(loaded: ReportSettings, id: string) {
    draft.value = copy(loaded.definition);
    accepted.value = JSON.stringify(draft.value);
    stored = JSON.stringify(loaded.definition);
    settings.value = loaded;
    session = id;
    error.value = "";
    replacing.value = false;
  }

  /** Loads the stored settings. Edits not stored yet stay, unless `discard`. */
  async function load(discard = false) {
    const doc = active.value;
    if (!doc || !shown.value) return;
    const token = ++loads;
    try {
      const loaded = await client.reportDefinition(doc.id);
      if (token !== loads) return;
      const same = session === doc.id;
      if (same && pending.value && !discard) return;
      // The form keeps its state (text being typed, open sections) when nothing changed
      if (same && !discard && JSON.stringify(loaded.definition) === stored) settings.value = loaded;
      else show(loaded, doc.id);
    } catch (cause) {
      if (token === loads) notify({ tone: "danger", title: "Report settings unavailable", text: messageOf(cause) });
    }
  }

  async function store(): Promise<boolean> {
    const target = session;
    // Edits made while a command runs are sent in the next round
    while (pending.value) {
      const sent = JSON.stringify(draft.value);
      try {
        const result = await client.command<ReportSettings>(target, "report.set_definition", {
          definition: JSON.parse(sent) as ReportDefinition,
        });
        // An answer to an earlier load would bring the old settings back
        loads += 1;
        accepted.value = sent;
        stored = JSON.stringify(result.value.definition);
        settings.value = result.value;
        error.value = "";
      } catch (cause) {
        error.value = messageOf(cause);
        return false;
      }
    }
    return true;
  }

  /** Stores the edits now; false when the backend rejects them. */
  function commit(): Promise<boolean> {
    clearTimeout(timer);
    storing ??= store().finally(() => (storing = null));
    return storing;
  }

  /** Back to the stored settings (after edits that were rejected). */
  function discard() {
    clearTimeout(timer);
    void load(true);
  }

  /** The report of a new project: cover fields, paper and sections (one undo entry). */
  function reset() {
    if (!settings.value) return;
    draft.value = copy(settings.value.defaults);
    void commit();
  }

  watch(
    draft,
    () => {
      clearTimeout(timer);
      if (pending.value) timer = setTimeout(() => void commit(), STORE_DELAY);
      else error.value = "";
    },
    { deep: true },
  );

  watch(
    () => [shown.value, active.value?.id, active.value?.state.revision] as const,
    async ([, id]) => {
      if (session && id !== session) {
        // The edits belong to the document left behind, which may be closed by now
        if (workspace.documents.value.some((doc) => doc.id === session) && !(await commit()))
          notify({ tone: "danger", title: "Report settings not stored", text: error.value });
        if (active.value?.id === session) return;
        settings.value = null;
        draft.value = null;
        session = "";
      } else if (!shown.value) await commit();
      await load();
    },
    { immediate: true },
  );

  // -- preview -------------------------------------------------------------------

  /** Last preview of each document: it stays on screen while the results are out of date. */
  const previews = shallowReactive(new Map<string, ReportPreview>());
  const previewError = ref("");
  const previewing = ref(false);
  /** What the shown previews were made from, by document. */
  const rendered = new Map<string, string>();
  let requests = 0;
  let previewTimer: ReturnType<typeof setTimeout> | undefined;

  const preview = computed(() => (active.value ? (previews.get(active.value.id) ?? null) : null));
  const results = computed<ReportResults>(() => {
    const analysis = active.value?.state.analysis;
    if (!analysis) return "none";
    if (analysis.stale) return "stale";
    return analysis.completed ? "current" : "failed";
  });
  /** The preview shows the results of an earlier state of the project. */
  const kept = computed(() => results.value === "stale" && !!preview.value?.results);

  /** Runs the preview job; `null` when a newer preview took its place. */
  async function render(id: string): Promise<ReportPreview | null> {
    // Listen before the request: a short job can finish before its answer
    const finished = new Map<string, JobFinished>();
    let settle = () => {};
    const stop = client.onEvent((event) => {
      if (event.event !== "job_finished" || event.kind !== "report_preview") return;
      finished.set(event.job, event);
      settle();
    });
    const stopExit = client.onExit(() => settle());
    try {
      const { job } = await client.reportPreview(id);
      if (!finished.has(job))
        await new Promise<void>((resolve, reject) => {
          settle = () => (finished.has(job) ? resolve() : workspace.connected.value ? undefined : reject());
        }).catch(() => {
          throw new Error("The calculation backend stopped");
        });
      const event = finished.get(job)!;
      if (event.status === "failed") throw new Error(event.error?.message ?? "The preview failed");
      if (event.status !== "finished") return null;
      return ((await client.job(id, job)).result as ReportPreview | null | undefined) ?? null;
    } finally {
      stop();
      stopExit();
    }
  }

  async function update(id: string, key: string) {
    const token = ++requests;
    previewing.value = true;
    try {
      // The backend's own state: the copy here may lag behind an edit, and a
      // preview without results must not replace the last one with them
      const { analysis } = await client.state(id);
      if (token !== requests) return;
      if (!analysis?.stale || !previews.get(id)?.results) {
        const result = await render(id);
        if (token !== requests || !result) return;
        // The project changed after the look at its state: its event asks again
        if (analysis?.completed && !analysis.stale && !result.results) return;
        previews.set(id, result);
      }
      rendered.set(id, key);
      previewError.value = "";
    } catch (cause) {
      if (token === requests) previewError.value = messageOf(cause);
    } finally {
      if (token === requests) previewing.value = false;
    }
  }

  /** What the report is made from; a change asks for a new preview. */
  const source = computed(() => {
    const doc = active.value;
    if (!shown.value || !doc) return "";
    const analysis = doc.state.analysis;
    return JSON.stringify([
      doc.id,
      // Another file can be opened into an untouched document
      doc.state.path,
      doc.state.revision,
      analysis && [analysis.job, analysis.stale, analysis.completed, analysis.rules_checked],
    ]);
  });

  function schedule(force = false) {
    clearTimeout(previewTimer);
    // An answer still to come is for an earlier state or another document
    requests += 1;
    previewing.value = false;
    const doc = active.value;
    const key = source.value;
    if (!doc || !key || (!force && rendered.get(doc.id) === key)) return;
    previewing.value = true;
    previewTimer = setTimeout(() => void update(doc.id, key), PREVIEW_DELAY);
  }

  watch(
    source,
    () => {
      previewError.value = "";
      schedule();
    },
    { immediate: true },
  );
  // The pages can be several MB: they go with their document
  watch(
    () => workspace.documents.value.map((doc) => doc.id),
    (ids) => {
      for (const id of previews.keys())
        if (!ids.includes(id)) {
          previews.delete(id);
          rendered.delete(id);
        }
    },
  );

  return {
    settings,
    draft,
    error,
    pending,
    locked,
    replacing,
    commit,
    discard,
    reset,
    preview,
    previewError,
    previewing,
    results,
    kept,
    refresh: () => schedule(true),
  };
}

export type Report = ReturnType<typeof createReport>;
