// SPDX-License-Identifier: GPL-3.0-or-later
import { afterEach, describe, expect, it } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { Quasar } from "quasar";
import BlocksPanel from "./BlocksPanel.vue";
import type { BlockEntry } from "../services/types";

const block = (values: Partial<BlockEntry>): BlockEntry => ({
  id: "a",
  source: "bundled",
  name: "SPN DB, 4 way",
  category: "Boards",
  description: "40 A incomer",
  family: "",
  options: {},
  count: 6,
  error: null,
  note: null,
  ...values,
});
const BLOCKS = [
  block({}),
  block({ id: "b", source: "user", name: "Lift feeder", category: "Mine", description: "" }),
  block({ id: "c", source: "user", name: "c", category: "", description: "", error: "The file is not a block" }),
];

function mountPanel(props = {}) {
  return mount(BlocksPanel, {
    props: { blocks: BLOCKS, active: null, ...props },
    global: { plugins: [Quasar] },
    attachTo: document.body,
  });
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("BlocksPanel", () => {
  it("lists the blocks by category and places one with a click", async () => {
    const wrapper = mountPanel({ active: "bundled:a" });
    expect(wrapper.findAll("summary").map((item) => item.text())).toEqual(["Boards", "Mine", "Other files"]);
    const item = wrapper.get('[data-block="a"]');
    expect(item.attributes("aria-pressed")).toBe("true");
    await item.trigger("click");
    expect(wrapper.emitted("insert")![0]).toEqual([BLOCKS[0]]);
  });

  it("searches in all words and opens the categories found", async () => {
    const wrapper = mountPanel();
    await wrapper.get('[data-testid="blocks-search"]').setValue("incomer 4");
    expect(wrapper.findAll("[data-block]").map((item) => item.attributes("data-block"))).toEqual(["a"]);
    expect(wrapper.get("details").element.open).toBe(true);
    await wrapper.get('[data-testid="blocks-search"]').setValue("nothing");
    expect(wrapper.text()).toContain("No block matches");
  });

  it("shows why a block cannot be used and does not place it", () => {
    const item = mountPanel().get('[data-block="c"]');
    expect(item.attributes("disabled")).toBeDefined();
    expect(item.text()).toContain("The file is not a block");
  });

  it("deletes only blocks of the user, after a question", async () => {
    const wrapper = mountPanel();
    expect(wrapper.findAll(".blocks__delete")).toHaveLength(2);
    await wrapper.get('[aria-label="Delete block Lift feeder"]').trigger("click");
    await flushPromises();
    expect(wrapper.emitted("delete")).toBeUndefined();
    expect(document.body.textContent).toContain("Delete “Lift feeder” from your library?");
    [...document.querySelectorAll("button")].find((button) => button.textContent?.trim() === "Delete")!.click();
    await flushPromises();
    expect(wrapper.emitted("delete")![0]).toEqual([BLOCKS[1]]);
  });

  it("shows variants as one item and deletes the one that is being placed", async () => {
    const variants = ["4", "8"].map((ways) =>
      block({ id: `v${ways}`, source: "user", name: `Mine ${ways} way`, family: "Mine", options: { Ways: ways } }),
    );
    const wrapper = mountPanel({ blocks: variants, active: "user:v8" });
    expect(wrapper.findAll("[data-block]")).toHaveLength(1);
    expect(wrapper.get("[data-block]").text()).toContain("Options: Ways");
    await wrapper.get(".blocks__delete").trigger("click");
    await flushPromises();
    expect(document.body.textContent).toContain("Delete “Mine (Ways: 8)” from your library?");
    await wrapper.setProps({ active: null });
    await wrapper.get('[data-testid="blocks-search"]').setValue("8 way");
    await wrapper.get("[data-block]").trigger("click");
    expect(wrapper.emitted("insert")![0]).toEqual([variants[1]]);
  });
});
