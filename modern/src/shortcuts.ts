// SPDX-License-Identifier: GPL-3.0-or-later
// Keyboard shortcuts shown in the shortcuts window (A16): the legacy
// shortcuts-overlay.ui entries plus the keys of the new shell and editor.
// Keys separated by a space are alternatives.

export interface ShortcutSection {
  title: string;
  items: [keys: string, text: string][];
}

/** Mouse actions and keys while placing or moving, shown over the drawing (ADR 0067). */
export function modeShortcuts(
  mode: "insert" | "paste" | "move",
  options: { rotatable?: boolean; ports?: number } = {},
): [keys: string, text: string][] {
  if (mode === "move")
    return [
      ["Click", "Drop the element here"],
      ["Escape", "Cancel, leave it where it was"],
      ["Right click", "Cancel"],
    ];
  const items: [string, string][] = [
    ["Click", "Place it"],
    ["Shift+click", "Place it and continue with another"],
  ];
  if (options.rotatable) items.push(["R", "Rotate"]);
  if ((options.ports ?? 0) > 1) items.push(["C", "Use the next port as the attachment point"]);
  items.push(["Escape", "Cancel"], ["Right click", "Cancel"]);
  return items;
}

export const SHORTCUT_SECTIONS: ShortcutSection[] = [
  {
    title: "General",
    items: [
      ["Ctrl+N", "New project"],
      ["Ctrl+O", "Open project"],
      ["Ctrl+S", "Save"],
      ["Ctrl+Shift+S", "Save as"],
      ["Ctrl+Shift+N", "New sheet (legacy Ctrl+N)"],
      ["Ctrl+X", "Cut"],
      ["Ctrl+C", "Copy"],
      ["Ctrl+V", "Paste"],
      ["Ctrl+Z", "Undo"],
      ["Ctrl+Shift+Z Ctrl+Y", "Redo"],
      ["F5", "Run analysis (settings dialog)"],
      ["Ctrl+P", "Print the drawing (system PDF viewer)"],
      ["F1", "Documentation"],
      ["Ctrl+?", "Keyboard shortcuts"],
    ],
  },
  {
    title: "Draw",
    items: [
      ["Ctrl+W", "Draw wire"],
      ["Ctrl+G", "Group selected elements"],
      ["Ctrl+A", "Select all elements"],
      ["Drag", "Pick up an element; click to drop it"],
      ["Escape", "Deselect all elements, cancel placing, moving or a wire"],
      ["Delete", "Delete selected elements"],
      ["R", "Rotate element while adding (or the selected element)"],
      ["C", "Cycle through ports of element while adding"],
      ["Shift+click", "Add to the selection; while adding, place another"],
      ["Enter", "Finish the wire"],
      ["Backspace", "Remove the last wire point"],
      ["Shift+Arrow", "Move the selection by one grid step"],
      ["] [", "Select the next or previous element"],
    ],
  },
  {
    title: "View",
    items: [
      ["Ctrl++", "Zoom in"],
      ["Ctrl+-", "Zoom out"],
      ["Ctrl+0 F", "Fit the sheet"],
      ["Ctrl+Wheel", "Zoom about the pointer"],
      ["Wheel Shift+Wheel", "Scroll vertically or horizontally"],
      ["Arrow", "Scroll"],
      ["Space+drag", "Pan (also middle or right drag)"],
    ],
  },
  {
    title: "Earthing design",
    items: [
      ["Enter", "Finish a strip or an outline (also a double click)"],
      ["Backspace", "Remove the last point"],
      ["Shift", "Straight along X or Y while drawing"],
      ["R", "Turn an electrode by 90°"],
      ["Shift+Arrow", "Move the selection by one grid step"],
      ["Drag Arrow", "Turn the 3D view"],
      ["Shift+drag", "Move the 3D view (also middle or right drag)"],
    ],
  },
];
