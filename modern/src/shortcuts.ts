// SPDX-License-Identifier: GPL-3.0-or-later
// Keyboard shortcuts shown in the shortcuts window (A16): the legacy
// shortcuts-overlay.ui entries plus the keys of the new shell and editor.
// Keys separated by a space are alternatives.

export interface ShortcutSection {
  title: string;
  items: [keys: string, text: string][];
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
      ["Escape", "Deselect all elements, cancel placing or a wire"],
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
];
