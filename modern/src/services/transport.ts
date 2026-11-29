// SPDX-License-Identifier: GPL-3.0-or-later
// Transports of the backend client. In the desktop app requests go through
// the Tauri command `backend_request` and events arrive as `backend-event`
// (Rust owns the sidecar process and the pipe). In a browser (`npm run dev`,
// Playwright) the Vite dev bridge relays the same JSON Lines protocol to a
// real Python backend over HTTP and server-sent events (tools/vite/backendBridge.ts).
import type { BackendErrorData, BackendEvent } from "./types";

export interface Transport {
  readonly kind: "tauri" | "bridge";
  request(method: string, params: Record<string, unknown> | undefined, session?: string): Promise<unknown>;
  /** Subscribes to backend events; returns an unsubscribe function. */
  onEvent(listener: (event: BackendEvent) => void): () => void;
  /** Called when the backend process exits unexpectedly. */
  onExit(listener: (detail: { status: string; stderr: string[] }) => void): () => void;
}

export const BRIDGE_PREFIX = "/__backend";

export function inTauri(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

function transportError(message: string): BackendErrorData {
  return { code: "BACKEND_ERROR", message };
}

export function createTauriTransport(): Transport {
  const core = import("@tauri-apps/api/core");
  const events = import("@tauri-apps/api/event");
  function subscribe<T>(name: string, listener: (payload: T) => void): () => void {
    const stop = events.then(({ listen }) => listen<T>(name, (event) => listener(event.payload)));
    return () => void stop.then((unlisten) => unlisten());
  }
  return {
    kind: "tauri",
    async request(method, params, session) {
      const { invoke } = await core;
      return invoke("backend_request", { method, params: params ?? null, session: session ?? null });
    },
    onEvent: (listener) => subscribe<BackendEvent>("backend-event", listener),
    onExit: (listener) => subscribe<{ status: string; stderr: string[] }>("backend-exited", listener),
  };
}

export function createBridgeTransport(base = BRIDGE_PREFIX): Transport {
  const eventListeners = new Set<(event: BackendEvent) => void>();
  const exitListeners = new Set<(detail: { status: string; stderr: string[] }) => void>();
  let source: EventSource | null = null;

  function connect() {
    if (source) return;
    source = new EventSource(`${base}/events`);
    source.addEventListener("backend-event", (message) => {
      const event = JSON.parse((message as MessageEvent<string>).data) as BackendEvent;
      eventListeners.forEach((listener) => listener(event));
    });
    source.addEventListener("backend-exited", (message) => {
      const detail = JSON.parse((message as MessageEvent<string>).data) as { status: string; stderr: string[] };
      exitListeners.forEach((listener) => listener(detail));
    });
  }

  return {
    kind: "bridge",
    async request(method, params, session) {
      let response: Response;
      try {
        response = await fetch(`${base}/request`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ method, params, session }),
        });
      } catch (error) {
        throw transportError(`Backend bridge unreachable: ${String(error)}`);
      }
      const reply = (await response.json()) as { result?: unknown; error?: BackendErrorData };
      if (reply.error) throw reply.error;
      return reply.result;
    },
    onEvent(listener) {
      connect();
      eventListeners.add(listener);
      return () => eventListeners.delete(listener);
    },
    onExit(listener) {
      connect();
      exitListeners.add(listener);
      return () => exitListeners.delete(listener);
    },
  };
}
