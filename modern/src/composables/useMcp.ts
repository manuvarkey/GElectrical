// SPDX-License-Identifier: GPL-3.0-or-later
// MCP server control (M13, mcp.md §4 and §6): status, settings (the MCP
// page of the program settings), start/stop, skills and the client
// configuration snippet. The listener lives in the
// Python backend; this module only calls the desktop-only `mcp.*` methods and
// follows `mcp_status` events (which never carry the connection token).
import { computed, ref, shallowRef } from "vue";
import { BackendError, type BackendClient } from "../services/backend";
import { openPath, writeClipboard } from "../services/native";
import type { McpSettings, McpStatus } from "../services/types";
import type { Notice } from "./useWorkspace";

/** Claude Code command that adds the server (streamable HTTP with the token header). */
export function claudeCodeCommand(status: Pick<McpStatus, "url" | "token">): string {
  return `claude mcp add --transport http gelectrical ${status.url} --header "Authorization: Bearer ${status.token ?? ""}"`;
}

/** Client configuration for assistants that accept an MCP server URL with headers. */
export function clientConfig(status: Pick<McpStatus, "url" | "token">): string {
  return JSON.stringify(
    {
      mcpServers: {
        gelectrical: {
          type: "http",
          url: status.url,
          headers: { Authorization: `Bearer ${status.token ?? ""}` },
        },
      },
    },
    null,
    2,
  );
}

export function createMcp(
  client: BackendClient,
  notify: (notice: Notice) => void,
  /** Shows the MCP settings (the MCP page of the program settings). */
  showSettings: () => void | Promise<void> = () => undefined,
) {
  const status = shallowRef<McpStatus | null>(null);
  /** The MCP settings are shown: errors appear there instead of as notices. */
  const open = ref(false);
  const busy = ref(false);
  const error = ref("");
  const running = computed(() => !!status.value?.running);

  function adopt(next: McpStatus) {
    // Events omit the token; keep the one from the last reply
    status.value = { ...next, token: next.token ?? status.value?.token };
  }

  async function run(action: () => Promise<McpStatus>, title: string): Promise<boolean> {
    busy.value = true;
    error.value = "";
    try {
      adopt(await action());
      return true;
    } catch (failure) {
      const text = failure instanceof Error ? failure.message : String(failure);
      error.value = text;
      if (!open.value) notify({ tone: "danger", title, text });
      return false;
    } finally {
      busy.value = false;
    }
  }

  async function load() {
    try {
      adopt(await client.mcpStatus());
    } catch (failure) {
      // Older backends without MCP: the ribbon stays disabled
      if (!(failure instanceof BackendError)) throw failure;
    }
  }

  client.onEvent((event) => {
    if (event.event === "mcp_status") adopt(event as McpStatus);
  });

  async function openDialog() {
    await load();
    error.value = "";
    await showSettings();
  }

  const configure = (values: McpSettings) => run(() => client.mcpConfigure(values), "MCP settings not saved");

  async function start() {
    if (!status.value?.enabled) {
      await openDialog();
      error.value = "Enable the MCP server, then start it.";
      return;
    }
    if (await run(() => client.mcpStart(), "The MCP server could not start"))
      notify({ tone: "info", title: "MCP server running", text: status.value?.url });
  }

  const stop = () => run(() => client.mcpStop(), "The MCP server could not stop");

  async function toggle() {
    if (running.value) await stop();
    else await start();
  }

  async function copyConfig() {
    if (!status.value) return;
    await writeClipboard(clientConfig(status.value));
    notify({ tone: "success", title: "MCP client configuration copied" });
  }

  /** Copies one connection snippet (Connect dialog). */
  async function copyText(text: string, title: string) {
    await writeClipboard(text);
    notify({ tone: "success", title });
  }

  /** Read only <-> read and write (only while the server is stopped; the backend enforces it). */
  async function toggleAccess() {
    const s = status.value;
    if (!s || s.running) return;
    const access = s.access === "read" ? "read-write" : "read";
    if (await run(() => client.mcpConfigure({ access }), "MCP access not changed"))
      notify({
        tone: "info",
        title: access === "read" ? "Assistants: read only" : "Assistants: read and write",
        text: access === "read" ? undefined : "Assistants may edit, analyse, save and export the open project.",
      });
  }

  async function openSkillsFolder() {
    try {
      await openPath((await client.mcpSkillsFolder()).path);
    } catch (failure) {
      error.value = failure instanceof Error ? failure.message : String(failure);
    }
  }

  async function refreshSkills() {
    if (await run(() => client.mcpRefreshSkills(), "Skill libraries not reloaded"))
      notify({ tone: "success", title: "Skills reloaded", text: libraryName() });
  }

  /** Chooses the skill set offered to assistants (applies at once). */
  async function setSkillLibrary(id: string) {
    if (id !== status.value?.skill_library)
      await run(() => client.mcpConfigure({ skill_library: id }), "Skill set not changed");
  }

  function libraryName() {
    const s = status.value;
    return s?.skills.libraries.find((item) => item.id === s.skill_library)?.name ?? s?.skill_library ?? "";
  }

  return {
    status,
    open,
    busy,
    error,
    running,
    load,
    openDialog,
    configure,
    start,
    stop,
    toggle,
    copyConfig,
    copyText,
    toggleAccess,
    openSkillsFolder,
    refreshSkills,
    setSkillLibrary,
    libraryName,
  };
}

export type McpControl = ReturnType<typeof createMcp>;
