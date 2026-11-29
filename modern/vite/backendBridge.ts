// SPDX-License-Identifier: GPL-3.0-or-later
// Development bridge (M9): lets the shell run in a browser against the real
// Python backend. The Vite dev server spawns `python -m modern.backend`
// (through pixi) and relays the JSON Lines protocol: POST /__backend/request
// sends one request and answers with its response; GET /__backend/events
// streams backend events as server-sent events. It replaces only the Tauri
// transport (frontend.md §8); the desktop app never uses it.
//
// Dev server only (`vite serve`, bound to 127.0.0.1). Requests must be
// same-origin JSON, so other web pages cannot drive the backend.
//
// Environment:
//   GELECTRICAL_BRIDGE=0             disable the bridge (also off under `tauri dev`,
//                                    which sets TAURI_ENV_PLATFORM: the shell runs its own sidecar)
//   GELECTRICAL_BACKEND_CMD="..."    backend command line (default: pixi run python -m modern.backend)
//   GELECTRICAL_USER_DATA_DIR=...    passed through to the backend (tests)
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import type { IncomingMessage, ServerResponse } from "node:http";
import type { Plugin } from "vite";

const PREFIX = "/__backend";
const ROOT = fileURLToPath(new URL("../..", import.meta.url));
const MAX_BODY = 4_000_000;

interface Pending {
  resolve: (message: Record<string, unknown>) => void;
}

class BackendProcess {
  private child: ChildProcessWithoutNullStreams | null = null;
  private pending = new Map<string, Pending>();
  private clients = new Set<ServerResponse>();
  private stderrTail: string[] = [];
  private nextId = 0;

  constructor(private readonly command: string[]) {}

  private start(): ChildProcessWithoutNullStreams {
    if (this.child) return this.child;
    const [program, ...args] = this.command;
    const child = spawn(program!, args, { cwd: ROOT, env: process.env, stdio: ["pipe", "pipe", "pipe"] });
    this.child = child;
    this.stderrTail = [];
    createInterface({ input: child.stdout }).on("line", (line) => this.onLine(line));
    createInterface({ input: child.stderr }).on("line", (line) => {
      this.stderrTail = [...this.stderrTail.slice(-199), line];
      if (process.env.GELECTRICAL_BRIDGE_VERBOSE) console.error(`[backend] ${line}`);
    });
    child.on("exit", (code, signal) => {
      if (this.child !== child) return;
      this.child = null;
      const status = `exit code ${code ?? signal}`;
      for (const [, pending] of this.pending) {
        pending.resolve({ error: { code: "BACKEND_ERROR", message: "Backend exited" } });
      }
      this.pending.clear();
      this.broadcast("backend-exited", { status, stderr: this.stderrTail.slice(-20) });
    });
    child.on("error", (error) => {
      console.error(`[backend bridge] could not start ${program}: ${error.message}`);
    });
    return child;
  }

  private onLine(line: string) {
    if (!line.trim()) return;
    let message: Record<string, unknown>;
    try {
      message = JSON.parse(line) as Record<string, unknown>;
    } catch {
      console.error(`[backend bridge] invalid protocol line: ${line.slice(0, 200)}`);
      return;
    }
    const id = message.id;
    if (typeof id === "string" && this.pending.has(id)) {
      this.pending.get(id)!.resolve(message);
      this.pending.delete(id);
    } else if ("event" in message) {
      this.broadcast("backend-event", message);
    }
  }

  request(body: { method?: unknown; params?: unknown; session?: unknown }): Promise<Record<string, unknown>> {
    const child = this.start();
    const id = `b-${++this.nextId}`;
    const message: Record<string, unknown> = { id, method: body.method };
    if (body.params !== undefined && body.params !== null) message.params = body.params;
    if (typeof body.session === "string") message.session = body.session;
    return new Promise((resolve) => {
      this.pending.set(id, { resolve });
      child.stdin.write(JSON.stringify(message) + "\n");
    });
  }

  subscribe(response: ServerResponse) {
    this.start();
    this.clients.add(response);
    response.on("close", () => this.clients.delete(response));
  }

  private broadcast(name: string, data: unknown) {
    const text = `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
    this.clients.forEach((client) => client.write(text));
  }

  stop() {
    const child = this.child;
    this.child = null;
    if (!child) return;
    child.stdin.end(JSON.stringify({ id: "bridge-shutdown", method: "shutdown" }) + "\n");
    setTimeout(() => child.kill(), 3000).unref();
  }
}

function sameOrigin(request: IncomingMessage): boolean {
  const origin = request.headers.origin;
  return !origin || origin === `http://${request.headers.host}`;
}

function readBody(request: IncomingMessage): Promise<string> {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks: Buffer[] = [];
    request.on("data", (chunk: Buffer) => {
      size += chunk.length;
      if (size > MAX_BODY) {
        reject(new Error("Request too large"));
        request.destroy();
      } else chunks.push(chunk);
    });
    request.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    request.on("error", reject);
  });
}

function defaultCommand(): string[] {
  const configured = process.env.GELECTRICAL_BACKEND_CMD;
  if (configured) return configured.split(" ").filter(Boolean);
  return ["pixi", "run", "--manifest-path", `${ROOT}pixi.toml`, "python", "-m", "modern.backend", "--no-log-file"];
}

export function backendBridge(): Plugin {
  let backend: BackendProcess | null = null;
  return {
    name: "gelectrical-backend-bridge",
    apply: "serve",
    configureServer(server) {
      if (process.env.GELECTRICAL_BRIDGE === "0" || process.env.TAURI_ENV_PLATFORM) return;
      backend = new BackendProcess(defaultCommand());
      server.httpServer?.on("close", () => backend?.stop());
      server.middlewares.use(PREFIX, (request, response) => {
        void (async () => {
          if (!sameOrigin(request)) {
            response.statusCode = 403;
            response.end();
            return;
          }
          if (request.method === "GET" && request.url === "/events") {
            response.writeHead(200, {
              "Content-Type": "text/event-stream",
              "Cache-Control": "no-cache",
              Connection: "keep-alive",
            });
            response.write(": connected\n\n");
            backend!.subscribe(response);
            return;
          }
          if (request.method !== "POST" || request.url !== "/request") {
            response.statusCode = 404;
            response.end();
            return;
          }
          if (!request.headers["content-type"]?.startsWith("application/json")) {
            response.statusCode = 415;
            response.end();
            return;
          }
          let reply: Record<string, unknown>;
          try {
            reply = await backend!.request(JSON.parse(await readBody(request)) as Record<string, unknown>);
          } catch (error) {
            reply = { error: { code: "INVALID_REQUEST", message: String(error) } };
          }
          response.setHeader("Content-Type", "application/json");
          response.end(JSON.stringify(reply));
        })();
      });
    },
  };
}
