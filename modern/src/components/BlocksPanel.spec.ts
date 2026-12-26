// SPDX-License-Identifier: GPL-3.0-or-later
import { afterEach, describe, expect, it } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { Quasar } from "quasar";
import BlocksPanel from "./BlocksPanel.vue";
import type { BlockItem } from "../services/types";

const board = (source: BlockItem["source"], name: string, category: string): BlockItem => ({
  source,
  category,
  name,
  error: null,
  variants: ["4", "8"].map((ways) => ({
    id: `${source}-${ways}`,
    name: `${name}, ${ways} way`,
    description: "40 A incomer",
    options: { Ways: ways },
  })),
});
const broken: BlockItem = {
  source: "user",
  category: "",
  name: "c",
  variants: [{ id: "c", name: "c", description: "", options: {} }],
  error: "The file is not a block",
};
const OWN = board("user", "Site DB", "Boards");
const STANDARD = board("bundled", "1 phase DB", "Boards");

function mountPanel(props = {}) {
  return mount(BlocksPanel, {
    props: { blocks: [OWN, broken, STANDARD], placed: null, ...props },
    global: { plugins: [Quasar] },
    attachTo: document.body,
  });
}
type Panel = ReturnType<typeof mountPanel>;
const search = (panel: Panel, text: string) => panel.get('[data-testid="blocks-search"]').setValue(text);

afterEach(() => {
  document.body.innerHTML = "";
});

describe("BlocksPanel", () => {
  it("shows the user's blocks first, open and apart from the standard ones", () => {
    const panel = mountPanel();
    expect(panel.findAll("h3").map((item) => item.text())).toEqual(["My blocks", "Standard blocks"]);
    expect(panel.findAll("summary").map((item) => item.text())).toEqual(["Boards", "Files with errors", "Boards"]);
    expect(panel.findAll("details").map((item) => item.element.open)).toEqual([true, true, false]);
    // Only the user's blocks can be deleted
    expect(panel.findAll(".blocks__library--user .blocks__delete")).toHaveLength(2);
    expect(panel.findAll(".blocks__library--bundled .blocks__delete")).toHaveLength(0);
  });

  it("says how to add a block when the user has none", () => {
    expect(
      mountPanel({ blocks: [STANDARD] })
        .get(".blocks__library--user")
        .text(),
    ).toContain("Save as block");
  });

  it("places the variant that the search names", async () => {
    const panel = mountPanel();
    await search(panel, "8 way 1 phase");
    expect(panel.findAll("h3").map((item) => item.text())).toEqual(["Standard blocks"]);
    expect(panel.get("details").element.open).toBe(true);
    await panel.get("[data-block]").trigger("click");
    expect(panel.emitted("insert")![0]).toEqual([{ item: STANDARD, variant: STANDARD.variants[1] }]);
    await search(panel, "nothing");
    expect(panel.text()).toContain("No block matches");
  });

  it("shows why a file cannot be used and does not place it", () => {
    const item = mountPanel().get('[data-block="c"]');
    expect(item.attributes("disabled")).toBeDefined();
    expect(item.text()).toContain("The file is not a block");
  });

  it("deletes the variant that is being placed, after a question", async () => {
    const placed = { item: OWN, variant: OWN.variants[1]! };
    const panel = mountPanel({ placed });
    expect(panel.get('[data-block="user-4"]').attributes("aria-pressed")).toBe("true");
    await panel.get('[aria-label="Delete block Site DB"]').trigger("click");
    await flushPromises();
    expect(panel.emitted("delete")).toBeUndefined();
    expect(document.body.textContent).toContain("Delete “Site DB (Ways: 8)” from your library?");
    [...document.querySelectorAll("button")].find((button) => button.textContent?.trim() === "Delete")!.click();
    await flushPromises();
    expect(panel.emitted("delete")![0]).toEqual([placed]);
  });
});
