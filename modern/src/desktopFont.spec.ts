// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { cssPixels, resolveDesktopFont } from "./desktopFont";

describe("desktop interface font", () => {
  it("converts points and pixels to whole CSS pixels", () => {
    expect(cssPixels("11pt")).toBe(15);
    expect(cssPixels("9pt")).toBe(12);
    expect(cssPixels("14.6667px")).toBe(15);
    expect(cssPixels("12")).toBe(12);
    expect(cssPixels("")).toBeNull();
    expect(cssPixels(null)).toBeNull();
    expect(cssPixels("large")).toBeNull();
  });

  it("takes the first family and size the sources give", () => {
    expect(resolveDesktopFont({ family: "Cantarell", size: "11pt" }, { family: "Segoe UI", size: "12px" })).toEqual({
      family: "Cantarell",
      size: 15,
    });
    expect(resolveDesktopFont({ family: null, size: null }, { family: "Segoe UI", size: "12px" })).toEqual({
      family: "Segoe UI",
      size: 12,
    });
    expect(resolveDesktopFont({ family: "Ubuntu" }, {}, { size: "13px" })).toEqual({ family: "Ubuntu", size: 13 });
  });

  it("leaves the EngineeringUI defaults without a desktop value", () => {
    expect(resolveDesktopFont({}, {})).toEqual({ family: "", size: null });
    expect(resolveDesktopFont({ family: "system-ui", size: "13px" })).toEqual({ family: "", size: 13 });
  });
});
