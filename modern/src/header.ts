// SPDX-License-Identifier: GPL-3.0-or-later
// Header bar definition (as GEstimator's title bar): application menu, common
// actions and end actions. Command ids map to handlers in useShell, like the
// ribbon commands.
import type { EuiHeaderAction, EuiMenuEntry } from "@kavilgroup/engineering-ui";
import type { RibbonState } from "./ribbon";

export interface HeaderState extends RibbonState {
  /** Desktop shell (client-side title bar): offers Close window. */
  desktop?: boolean;
  /** More than zero documents are open. */
  documents?: number;
}

export function applicationMenu(state: HeaderState): EuiMenuEntry[] {
  const offline = !state.connected;
  const exporting = offline || state.running;
  return [
    { id: "new", label: "New project", icon: "file", shortcut: "Ctrl+N", disabled: offline },
    { id: "open", label: "Open project…", icon: "folder", shortcut: "Ctrl+O", disabled: offline },
    { id: "save", label: "Save project", icon: "save", shortcut: "Ctrl+S", disabled: offline },
    { id: "save-as", label: "Save project as…", icon: "save", shortcut: "Ctrl+Shift+S", disabled: offline },
    { id: "close-project", label: "Close project", icon: "close", disabled: offline || !state.documents },
    "separator",
    { id: "export-drawing", label: "Export drawing PDF…", icon: "export", disabled: exporting },
    { id: "export-report-pdf", label: "Export report PDF…", icon: "file", disabled: exporting || !state.hasResults },
    { id: "print", label: "Print…", icon: "print", shortcut: "Ctrl+P", disabled: exporting },
    "separator",
    { id: "project-settings", label: "Project settings…", icon: "settings", disabled: offline },
    { id: "settings", label: "Program settings…", icon: "settings" },
    "separator",
    { id: "help", label: "Documentation", icon: "help", shortcut: "F1" },
    { id: "shortcuts", label: "Keyboard shortcuts", icon: "keyboard", shortcut: "Ctrl+?" },
    { id: "about", label: "About GElectrical", icon: "info" },
    ...(state.desktop
      ? (["separator", { id: "close-window", label: "Close window", icon: "close" }] as EuiMenuEntry[])
      : []),
  ];
}

export function headerActions(state: HeaderState): EuiHeaderAction[] {
  const offline = !state.connected;
  return [
    { id: "new", label: "New project", icon: "file", shortcut: "Ctrl+N", disabled: offline },
    {
      id: "open",
      label: "Open project",
      icon: "folder",
      tooltip: "Open a recent or other project",
      shortcut: "Ctrl+O",
      disabled: offline,
    },
    { id: "save", label: "Save project", icon: "save", shortcut: "Ctrl+S", disabled: offline },
    "separator",
    {
      id: "undo",
      label: "Undo",
      icon: "undo",
      tooltip: state.canUndo && state.undoText ? state.undoText : "Undo",
      shortcut: "Ctrl+Z",
      disabled: !state.canUndo,
    },
    {
      id: "redo",
      label: "Redo",
      icon: "redo",
      tooltip: state.canRedo && state.redoText ? state.redoText : "Redo",
      shortcut: "Ctrl+Shift+Z",
      disabled: !state.canRedo,
    },
    "separator",
    {
      id: "analyse",
      label: "Run analysis",
      icon: "power-flow",
      tooltip: "Analysis settings, then diagnostics, power flow and short circuit",
      shortcut: "F5",
      disabled: offline || state.running,
    },
  ];
}

export function headerEndActions(state: HeaderState): EuiHeaderAction[] {
  // Joined group of panel toggles (shown panels look pressed); the theme
  // toggle stands apart in a group of its own
  const group = "View";
  // The Report tab has no drawing, so it has none of the panels beside it
  return [
    {
      id: "toggle-left",
      label: "Elements and sheets panel",
      icon: "panel-left",
      pressed: state.showLeft && !state.report,
      disabled: state.report,
      tooltip: "Show or hide the elements and sheets panel",
      group,
    },
    {
      id: "toggle-bottom",
      label: "Messages panel",
      icon: "panel-bottom",
      pressed: state.showBottom,
      tooltip: "Show or hide the messages panel",
      group,
    },
    {
      id: "toggle-right",
      label: "Inspector panel",
      icon: "panel",
      pressed: state.showRight && !state.report,
      disabled: state.report,
      tooltip: "Show or hide the properties and results panel",
      group,
    },
    {
      id: "toggle-theme",
      label: "Dark theme",
      icon: "moon",
      pressed: state.dark,
      tooltip: "Use the dark appearance",
      group: "Appearance",
    },
    {
      id: "shortcuts",
      label: "Keyboard shortcuts",
      icon: "help",
      tooltip: "Shortcuts for drawing, editing and project commands",
      shortcut: "Ctrl+?",
    },
  ];
}
