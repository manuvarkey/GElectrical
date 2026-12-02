// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { expect, userEvent, waitFor, within } from "storybook/test";
import { EuiIcon } from "../src/icons";

const meta = {
  title: "Theme/Controls",
  render: () => ({
    components: { EuiIcon },
    template: `
      <div style="display:grid;gap:12px;max-width:520px;color:var(--eui-text)">
        <h2 class="eui-section-title">Fields</h2>
        <label for="c-name">Name</label>
        <input id="c-name" class="eui-input eui-input--block" placeholder="Feeder name" />
        <label for="c-path">Folder</label>
        <input id="c-path" class="eui-input eui-input--block eui-input--mono" value="/home/user/exports" />
        <label for="c-invalid">Rated current</label>
        <input id="c-invalid" class="eui-input" value="-4" aria-invalid="true" aria-describedby="c-invalid-msg" />
        <p id="c-invalid-msg" class="eui-text-error">Enter a positive current.</p>
        <label for="c-readonly">Reference</label>
        <input id="c-readonly" class="eui-input" value="CB-12" readonly />
        <label for="c-disabled">Disabled</label>
        <input id="c-disabled" class="eui-input" value="Not available" disabled />
        <label for="c-select">Curve</label>
        <select id="c-select" class="eui-input"><option>Breaker 63 A</option><option>Fuse 40 A</option></select>
        <label for="c-list">Items</label>
        <select id="c-list" class="eui-input eui-input--block" size="4">
          <optgroup label="Cables"><option>Cu 4 mm²</option><option>Cu 6 mm²</option></optgroup>
          <optgroup label="Breakers"><option>MCB 16 A</option></optgroup>
        </select>
        <label for="c-notes">Notes</label>
        <textarea id="c-notes" class="eui-input eui-input--block" rows="3"></textarea>
        <div class="eui-search">
          <EuiIcon name="search" :size="14" />
          <input type="search" placeholder="Search elements" aria-label="Search elements" />
        </div>
        <p class="eui-hint">Hints are small and muted.</p>
        <p class="eui-empty">No element matches.</p>
        <p class="eui-text-warning">Warning: fonts not installed.</p>
        <fieldset class="eui-fieldset eui-fieldset--row">
          <legend>Theme</legend>
          <label class="eui-check"><input type="radio" name="c-theme" checked />System</label>
          <label class="eui-check"><input type="radio" name="c-theme" />Light</label>
          <label class="eui-check"><input type="radio" name="c-theme" />Dark</label>
        </fieldset>
        <fieldset class="eui-fieldset eui-fieldset--plain">
          <legend class="eui-section-title">Short circuit</legend>
          <label class="eui-check"><input type="checkbox" checked />Symmetric fault</label>
          <label class="eui-check"><input type="checkbox" />Line-to-ground fault with a long label that wraps onto a second line in narrow layouts</label>
          <label class="eui-check"><input type="checkbox" disabled />Unavailable option</label>
        </fieldset>
        <table class="eui-table" aria-label="Item values">
          <tbody>
            <tr><th scope="row">In</th><td class="eui-numeric">63</td></tr>
            <tr><th scope="row">Icu</th><td class="eui-numeric">10</td></tr>
          </tbody>
        </table>
        <p>Press <kbd class="eui-kbd">Ctrl</kbd> <kbd class="eui-kbd">S</kbd> to save.</p>
        <h2 class="eui-section-title">Tooltips and dropdowns</h2>
        <div style="display:flex;gap:8px;align-items:center">
          <button type="button" class="eui-plain-button" aria-label="Zoom in" data-tooltip="Zoom in (+)" data-testid="tooltip-button">
            <EuiIcon name="zoom-in" :size="18" />
          </button>
          <span data-tooltip="Backend connected on port 8765">Connected</span>
        </div>
      </div>`,
  }),
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

export const Light: Story = { globals: { theme: "light" } };
export const Dark: Story = { globals: { theme: "dark" } };
export const Narrow: Story = {
  globals: { theme: "light" },
  decorators: [() => ({ template: '<div style="width:240px"><story /></div>' })],
};
export const Keyboard: Story = {
  globals: { theme: "light" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByLabelText("Name"));
    await userEvent.keyboard("Feeder 1");
    await expect(canvas.getByLabelText("Name")).toHaveValue("Feeder 1");
    const symmetric = canvas.getByLabelText("Symmetric fault");
    symmetric.focus();
    await userEvent.keyboard(" ");
    await expect(symmetric).not.toBeChecked();
    await expect(canvas.getByLabelText("Unavailable option")).toBeDisabled();

    // Keyboard focus shows the themed tooltip; Escape closes it.
    await userEvent.click(canvas.getByLabelText("Notes"));
    while (document.activeElement !== canvas.getByTestId("tooltip-button")) await userEvent.tab();
    await waitFor(() => expect(document.querySelector(".eui-tooltip")).toHaveTextContent("Zoom in (+)"));
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(document.querySelector(".eui-tooltip")).toBeNull());

    // The single select opens the themed listbox; arrows and Enter choose.
    const curve = canvas.getByLabelText("Curve") as HTMLSelectElement;
    curve.focus();
    await userEvent.keyboard("{ArrowDown}");
    const list = await waitFor(() => document.querySelector('[role="listbox"]') as HTMLElement);
    await expect(list).toHaveAccessibleName("Curve");
    await userEvent.keyboard("{ArrowDown}{Enter}");
    await expect(curve.value).toBe("Fuse 40 A");
    await expect(document.querySelector('[role="listbox"]')).toBeNull();
  },
};
