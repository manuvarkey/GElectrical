// SPDX-License-Identifier: GPL-3.0-or-later
// A calculation that runs without taking the project: it is not shown in the
// status bar, and commands that start another calculation stay available. The
// backend runs one job at a time, so whoever starts one cancels it as soon as
// something else has to run.
import type { BackendClient } from "../services/backend";
import type { BackendEvent, JobStarted } from "../services/types";

type JobFinished = Extract<BackendEvent, { event: "job_finished" }>;

export interface BackgroundJob<T> {
  /** The result; null when it was cancelled or the backend stopped. Rejects when the calculation failed. */
  done: Promise<T | null>;
  cancel(): void;
}

export function backgroundJob<T>(
  client: BackendClient,
  session: string,
  start: () => Promise<JobStarted>,
): BackgroundJob<T> {
  let cancelled = false;
  let job: string | null = null;
  const stopJob = () => job && void client.cancelJob(session, job).catch(() => {});

  async function work(): Promise<T | null> {
    // Listen before the request: a short job can finish before its answer
    const finished = new Map<string, JobFinished>();
    let settle = () => {};
    let stopped = false;
    const offEvent = client.onEvent((event) => {
      if (event.event !== "job_finished" || event.session !== session) return;
      finished.set(event.job, event);
      settle();
    });
    const offExit = client.onExit(() => {
      stopped = true;
      settle();
    });
    try {
      const id = (await start()).job;
      job = id;
      if (cancelled) stopJob();
      await new Promise<void>((resolve) => {
        settle = () => (stopped || finished.has(id)) && resolve();
        settle();
      });
      const event = finished.get(id);
      if (event?.status === "failed") throw new Error(event.error?.message ?? "The calculation failed");
      if (cancelled || event?.status !== "finished") return null;
      return (await client.job(session, id)).result as T;
    } finally {
      offEvent();
      offExit();
    }
  }

  return {
    done: work(),
    cancel() {
      cancelled = true;
      stopJob();
    },
  };
}
