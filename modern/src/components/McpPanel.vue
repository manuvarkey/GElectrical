<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- MCP server settings (M13, mcp.md §4), the MCP page of the program
     settings: off by default, read only by default, local listener with a
     connection token. Enable, access, port and skill set are settings the
     host applies (`changes` follows the edits); start/stop, a new token,
     copying the client configuration and the skills folder act at once.
     Port, access and token change only while the server is stopped (the
     backend enforces it). -->
<template>
  <div v-if="status" class="mcp" data-testid="mcp-panel">
    <section class="mcp__card mcp__state" :class="`mcp__state--${tone}`" aria-labelledby="mcp-state-title">
      <span class="mcp__state-icon"><EuiIcon :name="status.running ? 'link' : 'stop'" :size="20" /></span>
      <span class="mcp__state-text">
        <span id="mcp-state-title" class="mcp__state-title">{{ title }}</span>
        <span class="mcp__state-detail" role="status" data-testid="mcp-state">{{ statusText }}</span>
      </span>
      <QBtn
        class="eui-compact"
        :outline="!status.running"
        :flat="status.running"
        no-caps
        :label="status.running ? 'Stop server' : 'Start server'"
        :disable="busy || dirty || (!status.running && !status.enabled)"
        data-testid="mcp-start"
        @click="status.running ? emit('stop') : emit('start')"
      />
    </section>
    <p v-if="dirty" class="eui-hint mcp__note">Apply the changes before starting or stopping the server.</p>

    <section class="mcp__card" aria-labelledby="mcp-server">
      <h3 id="mcp-server" class="mcp__card-title"><EuiIcon name="settings" :size="16" />Server</h3>
      <p class="mcp__intro">
        AI assistants on this computer can connect to GElectrical through the Model Context Protocol and work on the
        project shown in the window. Every change they make appears under <em>AI changes</em> and can be undone.
      </p>
      <label class="eui-check">
        <input v-model="enabled" type="checkbox" data-testid="mcp-enabled" />
        Enable the MCP server
      </label>
      <span class="mcp__label">Access</span>
      <EuiChoiceCards
        :model-value="access"
        compact
        :options="accessOptions"
        label="Access of assistants"
        :disabled="status.running"
        data-testid="mcp-access"
        @update:model-value="access = $event as McpAccess"
      >
        <template #visual="{ option }">
          <span class="mcp__access-visual">
            <EuiIcon :name="option.value === 'read' ? 'search' : 'edit'" :size="22" />
          </span>
        </template>
      </EuiChoiceCards>
      <div class="mcp__row">
        <label for="mcp-port" class="mcp__label">Port</label>
        <input
          id="mcp-port"
          v-model.number="port"
          class="eui-input mcp__port"
          type="number"
          min="1024"
          max="65535"
          :disabled="status.running"
        />
      </div>
    </section>

    <section class="mcp__card" aria-labelledby="mcp-connection">
      <h3 id="mcp-connection" class="mcp__card-title"><EuiIcon name="link" :size="16" />Connection</h3>
      <dl class="mcp__facts">
        <div>
          <dt>Address</dt>
          <dd>
            <code data-testid="mcp-url">{{ status.url }}</code>
          </dd>
        </div>
        <div>
          <dt>Token</dt>
          <dd class="mcp__token">
            <code>{{ showToken ? status.token : "•".repeat(16) }}</code>
            <QBtn
              class="eui-compact"
              flat
              no-caps
              :label="showToken ? 'Hide' : 'Show'"
              @click="showToken = !showToken"
            />
            <QBtn
              class="eui-compact"
              flat
              no-caps
              label="New token"
              :disable="status.running || busy"
              @click="emit('configure', { regenerate_token: true })"
            />
          </dd>
        </div>
      </dl>
      <span class="mcp__actions">
        <QBtn
          class="eui-compact"
          outline
          no-caps
          label="Copy client configuration"
          data-testid="mcp-copy"
          @click="emit('copy')"
        />
      </span>
      <p class="eui-hint mcp__intro">
        Paste it into the assistant's MCP settings. The token gives access to your project: do not share it.
      </p>
    </section>

    <section class="mcp__card" aria-labelledby="mcp-skills">
      <h3 id="mcp-skills" class="mcp__card-title"><EuiIcon name="book" :size="16" />Skills</h3>
      <div class="mcp__row">
        <label for="mcp-library" class="mcp__label">Skill set</label>
        <select id="mcp-library" v-model="library" class="eui-input mcp__grow">
          <option v-for="item in status.skills.libraries" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select>
      </div>
      <span class="mcp__actions">
        <QBtn class="eui-compact" flat no-caps label="Skills folder" @click="emit('skills-folder')" />
        <QBtn class="eui-compact" flat no-caps label="Reload skills" :disable="busy" @click="emit('refresh-skills')" />
      </span>
      <p v-if="status.skills.issues.length" class="eui-text-warning mcp__intro" role="note">
        Skill library problems: {{ status.skills.issues.join("; ") }}
      </p>
    </section>
    <p v-if="error" class="eui-text-error mcp__note" role="alert">{{ error }}</p>
  </div>
  <p v-else class="eui-hint mcp__note">The MCP server is not available in this backend.</p>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { QBtn } from "quasar";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { EuiChoiceCards } from "@kavilgroup/engineering-ui/controls";
import type { McpAccess, McpSettings, McpStatus } from "../services/types";

const props = defineProps<{ status: McpStatus | null; busy?: boolean; error?: string }>();
const emit = defineEmits<{
  configure: [values: McpSettings];
  start: [];
  stop: [];
  copy: [];
  "skills-folder": [];
  "refresh-skills": [];
}>();
/** Unapplied settings (only the values that differ from the server's). */
const changes = defineModel<McpSettings>("changes", { default: () => ({}) });

const accessOptions = [
  { value: "read", label: "Read only", description: "Assistants can inspect the project and results" },
  { value: "read-write", label: "Read and write", description: "Assistants can also edit, analyse, save and export" },
];
const enabled = ref(false);
const access = ref<McpAccess>("read");
const port = ref(8766);
const library = ref("generic");
const showToken = ref(false);

function reset() {
  const s = props.status;
  if (!s) return;
  enabled.value = s.enabled;
  access.value = s.access;
  port.value = s.port;
  library.value = s.skill_library;
}

watch(() => props.status, reset, { immediate: true });

watch(
  [enabled, access, port, library, () => props.status],
  () => {
    const s = props.status;
    const out: McpSettings = {};
    if (s) {
      if (enabled.value !== s.enabled) out.enabled = enabled.value;
      if (access.value !== s.access) out.access = access.value;
      if (port.value !== s.port) out.port = port.value;
      if (library.value !== s.skill_library) out.skill_library = library.value;
    }
    if (JSON.stringify(out) !== JSON.stringify(changes.value)) changes.value = out;
  },
  { immediate: true },
);

const dirty = computed(() => Object.keys(changes.value).length > 0);
const tone = computed(() => (props.status?.error ? "danger" : props.status?.running ? "success" : "neutral"));
const title = computed(() => {
  const s = props.status;
  if (!s) return "";
  if (s.running) return "Running";
  return s.enabled ? "Stopped" : "Turned off";
});

const statusText = computed(() => {
  const s = props.status;
  if (!s) return "";
  if (s.error) return s.error;
  if (!s.running) return s.enabled ? "Start the server to let assistants connect." : "Enable the server to use it.";
  const mode = s.access === "read" ? "read only" : "read and write";
  const last = s.last_tool ? `, last: ${s.last_tool}` : "";
  return `${mode}: ${s.requests} request${s.requests === 1 ? "" : "s"}${last}.`;
});

defineExpose({ reset });
</script>

<style scoped>
.mcp {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
  padding: var(--eui-space-2) var(--eui-space-6) var(--eui-space-4);
}
.mcp__card {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
  padding: var(--eui-space-4);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius-large);
  background: var(--eui-panel);
}
.mcp__card-title {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  margin: 0;
  font-size: var(--eui-font-size-heading);
  font-weight: 600;
}
.mcp__state {
  flex-direction: row;
  align-items: center;
}
.mcp__state-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--eui-raised);
  color: var(--eui-text-muted);
}
.mcp__state--success .mcp__state-icon {
  background: var(--eui-success-soft);
  color: var(--eui-success);
}
.mcp__state--danger .mcp__state-icon {
  color: var(--eui-danger);
}
.mcp__state-text {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}
.mcp__state-title {
  font-weight: 600;
}
.mcp__state-detail {
  color: var(--eui-text-muted);
  overflow-wrap: anywhere;
}
.mcp__intro,
.mcp__note {
  margin: 0;
}
.mcp__label {
  color: var(--eui-text-muted);
}
.mcp__row {
  display: flex;
  align-items: center;
  gap: var(--eui-space-3);
}
.mcp__port {
  width: 7rem;
}
.mcp__grow {
  flex: 1;
  min-width: 0;
}
.mcp__access-visual {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--eui-icon-accent);
}
.mcp__facts {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  margin: 0;
}
.mcp__facts > div {
  display: grid;
  grid-template-columns: 5rem minmax(0, 1fr);
  align-items: center;
  gap: var(--eui-space-3);
}
.mcp__facts dt {
  color: var(--eui-text-muted);
  font-weight: normal;
}
.mcp__facts dd {
  margin: 0;
  overflow-wrap: anywhere;
}
.mcp__token {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--eui-space-2);
}
.mcp__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--eui-space-2);
}
</style>
