// SPDX-License-Identifier: GPL-3.0-or-later
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import CategoryTree from "./CategoryTree.vue";

describe("CategoryTree", () => {
  const marks = (search: string) =>
    mount(CategoryTree, {
      props: { label: "Library", search, categories: [{ category: "MCB - L&T", items: ["16A, B+ Curve"] }] },
    })
      .findAll("mark")
      .map((mark) => mark.text());

  it("marks each word of the search", () => {
    expect(marks("16a mcb")).toEqual(["MCB", "16A"]);
    expect(marks("b+ l&t")).toEqual(["L&T", "B+"]);
    expect(marks(" ")).toEqual([]);
  });
});
