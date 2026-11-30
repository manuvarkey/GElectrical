<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- MCP server settings (M13, mcp.md §4): off by default, read only by
     default, local listener with a connection token. Port, access and token
     change only while the server is stopped (the backend enforces it). -->
<template>
  <EuiDialog
    :model-value="modelValue"
    title="MCP server"
    :width="560"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="status" class="mcp">
      <p class="mcp__intro">
        AI assistants on this computer can connect to GElectrical through the Model Context Protocol and work on the
        project shown in the window. Every change they make appears under <em>AI changes</em> and can be undone.
      </p>

      <label class="mcp__check">
        <input v-model="enabled" type="checkbox" data-testid="mcp-enabled" />
        Enable the MCP server
      </label>

      <fieldset class="mcp__group" :disabled="status.running">
        <legend>Access</legend>
        <label class="mcp__check">
          <input v-model="access" type="radio" name="mcp-access" value="read" />
          Read only: assistants can inspect the project and results
        </label>
        <label class="mcp__check">
          <input v-model="access" type="radio" name="mcp-access" value="read-write" data-testid="mcp-read-write" />
          Read and write: assistants can also edit, analyse, save and export
        </label>
      </fieldset>

      <div class="mcp__row">
        <label for="mcp-port">Port</label>
        <input
          id="mcp-port"
          v-model.number="port"
          class="mcp__input mcp__input--port"
          type="number"
          min="1024"
          max="65535"
          :disabled="status.running"
        />
        <label for="mcp-library">Skill library</label>
        <select id="mcp-library" v-model="library" class="mcp__input">
          <option v-for="item in status.skills.libraries" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select>
      </div>

      <fieldset class="mcp__group">
        <legend>Connection</legend>
        <div class="mcp__row">
          <span class="mcp__key">Address</span>
          <code class="mcp__value" data-testid="mcp-url">{{ status.url }}</code>
        </div>
        <div class="mcp__row">
          <span class="mcp__key">Token</span>
          <code class="mcp__value">{{ showToken ? status.token : "•".repeat(16) }}</code>
          <QBtn flat dense no-caps size="sm" :label="showToken ? 'Hide' : 'Show'" @click="showToken = !showToken" />
          <QBtn
            flat
            dense
            no-caps
            size="sm"
            label="New token"
            :disabled="status.running || busy"
            @click="emit('configure', { regenerate_token: true })"
          />
        </div>
        <QBtn
          outline
          dense
          no-caps
          size="sm"
          label="Copy client configuration"
          data-testid="mcp-copy"
          @click="emit('copy')"
        />
        <p class="mcp__hint">
          Paste it into the assistant's MCP settings. The token gives access to your project: do not share it.
        </p>
      </fieldset>

      <p class="mcp__status" role="status" data-testid="mcp-state">
        {{ statusText }}
      </p>
      <p v-if="status.skills.issues.length" class="mcp__hint">
        Skill library problems: {{ status.skills.issues.join("; ") }}
      </p>
      <p v-if="error" class="mcp__error" role="alert">{{ error }}</p>
    </div>
    <template #actions>
      <QBtn flat no-caps label="Skills folder" @click="emit('skills-folder')" />
      <QBtn flat no-caps label="Reload skills" :disabled="busy" @click="emit('refresh-skills')" />
      <span class="mcp__spacer" />
      <QBtn flat no-caps label="Close" @click="emit('update:modelValue', false)" />
      <QBtn
        flat
        no-caps
        :label="status?.running ? 'Stop' : 'Start'"
        :disabled="busy || (!status?.running && !status?.enabled)"
        data-testid="mcp-start"
        @click="status?.running ? emit('stop') : emit('start')"
      />
      <QBtn
        unelevated
        no-caps
        color="primary"
        label="Apply"
        :disabled="busy || !dirty"
        data-testid="mcp-apply"
        @click="apply"
      />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import type { McpAccess, McpSettings, McpStatus } from "../services/types";

const props = defineProps<{ modelValue: boolean; status: McpStatus | null; busy?: boolean; error?: string }>();
const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  configure: [values: McpSettings];
  start: [];
  stop: [];
  copy: [];
  "skills-folder": [];
  "refresh-skills": [];
}>();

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

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      showToken.value = false;
      reset();
    }
  },
);
watch(() => props.status, reset);

const changes = computed<McpSettings>(() => {
  const s = props.status;
  const out: McpSettings = {};
  if (!s) return out;
  if (enabled.value !== s.enabled) out.enabled = enabled.value;
  if (access.value !== s.access) out.access = access.value;
  if (port.value !== s.port) out.port = port.value;
  if (library.value !== s.skill_library) out.skill_library = library.value;
  return out;
});
const dirty = computed(() => Object.keys(changes.value).length > 0);

const statusText = computed(() => {
  const s = props.status;
  if (!s) return "";
  if (s.error) return s.error;
  if (!s.running) return s.enabled ? "Stopped." : "Turned off.";
  const mode = s.access === "read" ? "read only" : "read and write";
  const last = s.last_tool ? `, last: ${s.last_tool}` : "";
  return `Running (${mode}): ${s.requests} request${s.requests === 1 ? "" : "s"}${last}.`;
});

function apply() {
  if (dirty.value) emit("configure", changes.value);
}
</script>

<style scoped>
.mcp {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
}
.mcp__intro,
.mcp__status {
  margin: 0;
}
.mcp__group {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  margin: 0;
  padding: var(--eui-space-2) var(--eui-space-3);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
}
.mcp__check,
.mcp__row {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
}
.mcp__input {
  min-height: var(--eui-row-height);
  padding: 0 var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-field);
  color: var(--eui-text);
  font: inherit;
}
.mcp__input--port {
  width: 6rem;
}
.mcp__key {
  min-width: 4rem;
  color: var(--eui-text-muted);
}
.mcp__value {
  flex: 1;
  overflow-wrap: anywhere;
}
.mcp__hint {
  margin: 0;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.mcp__error {
  margin: 0;
  color: var(--eui-danger);
}
.mcp__spacer {
  flex: 1;
}
</style>
