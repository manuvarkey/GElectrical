<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- About dialog (A17): the legacy GtkAboutDialog's logo, version,
     description, website, author and licence, plus the component versions
     the backend reports, credits and links to the documentation, source code
     and issue tracker. Links open in the system browser (host `open`). -->
<template>
  <EuiDialog
    :model-value="modelValue"
    title="About GElectrical"
    :width="520"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="about">
      <header class="about__head">
        <img class="about__logo" :src="logo" alt="" width="72" height="72" />
        <span class="about__title">
          <span class="about__name">GElectrical</span>
          <span class="about__version" data-testid="about-version">{{
            version ? `Version ${version}` : "Version unknown"
          }}</span>
        </span>
      </header>
      <p class="about__summary">
        Free and open-source electrical system analysis software for LV/MV electrical distribution networks.
      </p>
      <nav class="about__links" aria-label="Links">
        <QBtn
          v-for="link in links"
          :key="link.url"
          class="eui-compact"
          flat
          no-caps
          :label="link.label"
          :data-url="link.url"
          @click="emit('open', link.url)"
        />
      </nav>

      <EuiTabs v-model="tab" :tabs="tabs" label="About GElectrical" />
      <section v-if="tab === 'credits'" class="about__panel" role="tabpanel" aria-label="Credits">
        <dl class="about__facts">
          <div>
            <dt>Author</dt>
            <dd>
              Manu Varkey<br />
              <span class="about__muted">Central Public Works Department</span>
            </dd>
          </div>
          <div>
            <dt>Built with</dt>
            <dd>
              pandapower (power flow and short circuit), Tauri, Vue, Quasar, Apache ECharts, Jinja and WeasyPrint
              (reports), osifont and Iosevka fonts.
            </dd>
          </div>
        </dl>
      </section>
      <section v-else-if="tab === 'components'" class="about__panel" role="tabpanel" aria-label="Components">
        <table v-if="componentRows.length" class="about__table" data-testid="about-components">
          <tbody>
            <tr>
              <th scope="row">GElectrical</th>
              <td>{{ version || "–" }}</td>
            </tr>
            <tr v-for="[name, value] in componentRows" :key="name">
              <th scope="row">{{ name }}</th>
              <td>{{ value }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="eui-hint">The backend did not report its components.</p>
      </section>
      <section v-else class="about__panel" role="tabpanel" aria-label="Licence">
        <p>Copyright © 2020–2026 Manu Varkey.</p>
        <p>
          GElectrical is free software: you can redistribute it and modify it under the terms of the GNU General Public
          License as published by the Free Software Foundation, version 3 of the License or (at your option) any later
          version.
        </p>
        <p class="about__muted">
          It is distributed in the hope that it will be useful, but without any warranty; without even the implied
          warranty of merchantability or fitness for a particular purpose. Check the results of every analysis before
          relying on them.
        </p>
        <p class="about__muted">The EngineeringUI component library is available under the MIT licence.</p>
      </section>
    </div>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiTabs } from "@kavilgroup/engineering-ui/navigation";
import logo from "../../src-tauri/icons/128x128.png";
import { HELP_URL, ISSUES_URL, LICENCE_URL, SOURCE_URL, WEBSITE_URL } from "../links";

const props = defineProps<{ modelValue: boolean; version: string; components?: Record<string, string> }>();
const emit = defineEmits<{ "update:modelValue": [value: boolean]; open: [url: string] }>();

const links = [
  { label: "Website", url: WEBSITE_URL },
  { label: "Documentation", url: HELP_URL },
  { label: "Source code", url: SOURCE_URL },
  { label: "Report an issue", url: ISSUES_URL },
  { label: "Licence text", url: LICENCE_URL },
];
const tabs = [
  { id: "credits", label: "Credits", testid: "about-tab-credits" },
  { id: "components", label: "Components", testid: "about-tab-components" },
  { id: "licence", label: "Licence", testid: "about-tab-licence" },
];
const tab = ref("credits");
const componentRows = computed(() => Object.entries(props.components ?? {}));
</script>

<style scoped>
.about {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
}
.about__head {
  display: flex;
  align-items: center;
  gap: var(--eui-space-4);
}
.about__logo {
  flex: none;
}
.about__title {
  display: flex;
  flex-direction: column;
}
.about__name {
  font-size: calc(var(--eui-font-size-heading) * 1.4);
  font-weight: 600;
}
.about__version,
.about__muted {
  color: var(--eui-text-muted);
}
.about__summary,
.about__panel p {
  margin: 0;
}
.about__links {
  display: flex;
  flex-wrap: wrap;
  gap: var(--eui-space-1);
  margin-left: calc(-1 * var(--eui-space-2));
}
.about__panel {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-height: 150px;
}
.about__facts {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
  margin: 0;
}
.about__facts > div {
  display: grid;
  grid-template-columns: 6rem minmax(0, 1fr);
  gap: var(--eui-space-3);
}
.about__facts dt {
  color: var(--eui-text-muted);
}
.about__facts dd {
  margin: 0;
}
.about__table {
  border-collapse: collapse;
}
.about__table th,
.about__table td {
  padding: 2px var(--eui-space-4) 2px 0;
  text-align: start;
}
.about__table th {
  color: var(--eui-text-muted);
  font-weight: normal;
}
</style>
