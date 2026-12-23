// SPDX-License-Identifier: GPL-3.0-or-later
// Report settings (ADR 0031): the report dialog's state and its backend
// calls. Python validates and stores the definition (one command, one undo
// entry) and renders the preview; this module only collects input.
import { ref, shallowRef } from "vue";
import { BackendError } from "../services/backend";
import type { BackendEvent, ReportDefinition, ReportPreview, ReportSettings } from "../services/types";
import type { Editor } from "./useEditor";
import type { Notice, Workspace } from "./useWorkspace";

type JobFinished = Extract<BackendEvent, { event: "job_finished" }>;

export function createReport(workspace: Workspace, editor: Editor, notify: (notice: Notice) => void) {
  const client = workspace.client;
  const settings = shallowRef<ReportSettings | null>(null);
  const error = ref("");
  const busy = ref(false);

  function report(cause: unknown, title: string) {
    notify({ tone: "danger", title, text: cause instanceof Error ? cause.message : String(cause) });
  }

  async function open() {
    const doc = workspace.active.value;
    if (!doc) return;
    error.value = "";
    try {
      settings.value = await client.reportDefinition(doc.id);
    } catch (cause) {
      report(cause, "Report settings unavailable");
    }
  }

  function close() {
    settings.value = null;
  }

  /**
   * Preview of a definition (not applied); throws the backend message. It is a
   * job, so editing goes on meanwhile. Resolves `null` when a newer preview
   * took its place.
   */
  async function preview(definition: ReportDefinition, includeGraphs: boolean): Promise<ReportPreview | null> {
    const doc = workspace.active.value;
    if (!doc) throw new Error("No project");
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
      const { job } = await client.reportPreview(doc.id, definition, includeGraphs);
      if (!finished.has(job))
        await new Promise<void>((resolve, reject) => {
          settle = () => (finished.has(job) ? resolve() : workspace.connected.value ? undefined : reject());
        }).catch(() => {
          throw new Error("The calculation backend stopped");
        });
      const event = finished.get(job)!;
      if (event.status === "failed") throw new Error(event.error?.message ?? "The preview failed");
      if (event.status !== "finished") return null;
      return ((await client.job(doc.id, job)).result as ReportPreview | null | undefined) ?? null;
    } finally {
      stop();
      stopExit();
    }
  }

  /** Applies the definition; resolves true when stored. */
  async function apply(definition: ReportDefinition, includeGraphs: boolean): Promise<boolean> {
    busy.value = true;
    error.value = "";
    try {
      const result = await editor.run<ReportSettings>(
        "report.set_definition",
        { definition, include_graphs: includeGraphs },
        "Could not change the report settings",
        (cause: BackendError) => {
          error.value = cause.message;
          return true;
        },
      );
      if (!result) return false;
      settings.value = null;
      return true;
    } finally {
      busy.value = false;
    }
  }

  return { settings, error, busy, open, close, preview, apply };
}

export type Report = ReturnType<typeof createReport>;
