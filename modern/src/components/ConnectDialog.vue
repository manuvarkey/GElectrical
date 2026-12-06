<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Connect an AI assistant (Assistant › Connect, mcp.md §4): how assistants
     use GElectrical through the MCP server, and the connection snippets to
     copy (Claude Code command, JSON configuration, endpoint and header).
     The token is masked on screen; the copy buttons copy the real value.
     Layout after Open Planner Studio's connection details, kept short. -->
<template>
  <EuiDialog
    :model-value="modelValue"
    title="Connect an AI assistant"
    :width="600"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="status" class="connect" data-testid="mcp-connect">
      <section class="connect__state" :class="`connect__state--${tone}`" role="status">
        <span class="connect__dot" aria-hidden="true"></span>
        <span class="connect__state-text">{{ stateText }}</span>
        <QBtn
          v-if="!status.running && status.enabled"
          class="eui-compact"
          outline
          no-caps
          label="Start server"
          :disable="busy"
          data-testid="connect-start"
          @click="emit('start')"
        />
        <QBtn
          v-else-if="!status.enabled"
          class="eui-compact"
          outline
          no-caps
          label="MCP settings"
          @click="emit('settings')"
        />
      </section>

      <section class="connect__section" aria-labelledby="connect-use">
        <h3 id="connect-use" class="connect__title">Using AI assistants</h3>
        <ol class="connect__steps">
          <li>
            Start the server on the Assistant tab. It is
            <strong>{{ status.access === "read" ? "read only" : "read and write" }}</strong>: read only lets assistants
            inspect the project and results; read and write also lets them edit, analyse, save and export.
          </li>
          <li>Add GElectrical to your assistant with one of the snippets below (once per assistant).</li>
          <li>
            Ask it to work on the project shown in the window. Every change appears under <em>AI changes</em> and can be
            undone.
          </li>
        </ol>
      </section>

      <section class="connect__section" aria-labelledby="connect-config">
        <h3 id="connect-config" class="connect__title">Configuration</h3>
        <EuiTabs v-model="tab" :tabs="tabs" label="Configuration snippets" />
        <div class="connect__snippet" role="tabpanel" :aria-label="current.label">
          <p class="connect__hint">{{ current.hint }}</p>
          <pre class="connect__code" data-testid="connect-snippet"><code>{{ current.shown }}</code></pre>
          <span class="connect__actions">
            <QBtn
              class="eui-compact"
              flat
              no-caps
              :label="showToken ? 'Hide token' : 'Show token'"
              @click="showToken = !showToken"
            />
            <QBtn
              class="eui-compact"
              outline
              no-caps
              label="Copy"
              data-testid="connect-copy"
              @click="emit('copy', current.text, current.copied)"
            />
          </span>
        </div>
        <p class="eui-hint connect__note">
          The token gives access to your project: do not share it. A new token (MCP settings) disconnects every
          assistant.
        </p>
      </section>
    </div>
    <p v-else class="eui-hint">The MCP server is not available in this backend.</p>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiTabs } from "@kavilgroup/engineering-ui/navigation";
import { claudeCodeCommand, clientConfig } from "../composables/useMcp";
import type { McpStatus } from "../services/types";

const props = defineProps<{ modelValue: boolean; status: McpStatus | null; busy?: boolean }>();
const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  start: [];
  settings: [];
  copy: [text: string, title: string];
}>();

const tab = ref("claude-code");
const showToken = ref(false);
const tabs = [
  { id: "claude-code", label: "Claude Code", testid: "connect-tab-claude-code" },
  { id: "json", label: "JSON configuration", testid: "connect-tab-json" },
  { id: "endpoint", label: "Other clients", testid: "connect-tab-endpoint" },
];

const MASK = "•".repeat(16);

const current = computed(() => {
  const s = props.status ?? { url: "", token: "" };
  const masked = { url: s.url, token: showToken.value ? s.token : MASK };
  switch (tab.value) {
    case "json":
      return {
        label: "JSON configuration",
        hint: "For assistants configured with an mcpServers file, such as .mcp.json in a project folder.",
        text: clientConfig(s),
        shown: clientConfig(masked),
        copied: "MCP JSON configuration copied",
      };
    case "endpoint": {
      const lines = (token: string | undefined) =>
        `URL:        ${s.url}\nTransport:  Streamable HTTP\nHeader:     Authorization: Bearer ${token ?? ""}`;
      return {
        label: "Other clients",
        hint: "For any MCP client that connects to a local HTTP server with a request header.",
        text: lines(s.token),
        shown: lines(masked.token),
        copied: "MCP endpoint details copied",
      };
    }
    default:
      return {
        label: "Claude Code",
        hint: "Run in a terminal; GElectrical is then available in Claude Code sessions.",
        text: claudeCodeCommand(s),
        shown: claudeCodeCommand(masked),
        copied: "Claude Code command copied",
      };
  }
});

const tone = computed(() => (props.status?.error ? "danger" : props.status?.running ? "success" : "neutral"));
const stateText = computed(() => {
  const s = props.status;
  if (!s) return "";
  if (s.error) return `Error: ${s.error}`;
  if (s.running) return `Server running at ${s.url}`;
  return s.enabled
    ? "Server stopped: start it so that assistants can connect."
    : "Server turned off: enable it in the MCP settings first.";
});
</script>

<style scoped>
.connect {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-4);
}
.connect__state {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  padding: var(--eui-space-2) var(--eui-space-3);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  background: var(--eui-raised);
  --connect-dot: var(--eui-text-muted);
}
.connect__state--success {
  background: var(--eui-success-soft);
  --connect-dot: var(--eui-success);
}
.connect__state--danger {
  background: var(--eui-danger-soft);
  --connect-dot: var(--eui-danger);
}
.connect__dot {
  flex: none;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--connect-dot);
}
.connect__state-text {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.connect__section {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
}
.connect__title {
  margin: 0;
  font-size: var(--eui-font-size-heading);
  font-weight: 600;
}
.connect__steps {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-1);
  margin: 0;
  padding-inline-start: 1.4em;
}
.connect__snippet {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
}
.connect__hint,
.connect__note {
  margin: 0;
}
.connect__hint {
  color: var(--eui-text-muted);
}
.connect__code {
  margin: 0;
  padding: var(--eui-space-2) var(--eui-space-3);
  overflow-x: auto;
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  background: var(--eui-raised);
  font-size: var(--eui-font-size-small);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.connect__actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--eui-space-2);
}
</style>
