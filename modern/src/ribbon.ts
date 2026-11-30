// SPDX-License-Identifier: GPL-3.0-or-later
// Ribbon definition for the shell. Command ids map to handlers in useShell.
import type { EuiRibbonTab } from "@kavilgroup/engineering-ui";

export interface RibbonState {
  showLeft: boolean;
  showRight: boolean;
  showBottom: boolean;
  dark: boolean;
  connected: boolean;
  running: boolean;
  canUndo: boolean;
  canRedo: boolean;
  /** Current (not stale) completed results. */
  hasResults: boolean;
}

export function ribbonTabs(state: RibbonState): EuiRibbonTab[] {
  const offline = !state.connected;
  return [
    {
      id: "home",
      label: "Home",
      groups: [
        {
          id: "file",
          label: "File",
          commands: [
            { id: "new", label: "New", icon: "file", shortcut: "Ctrl+N", disabled: offline },
            { id: "open", label: "Open", icon: "folder", shortcut: "Ctrl+O", disabled: offline },
            { id: "save", label: "Save", icon: "save", shortcut: "Ctrl+S", disabled: offline },
            { id: "save-as", label: "Save as", icon: "save", shortcut: "Ctrl+Shift+S", disabled: offline },
          ],
        },
        {
          id: "edit",
          label: "Edit",
          commands: [
            { id: "undo", label: "Undo", icon: "undo", shortcut: "Ctrl+Z", disabled: !state.canUndo },
            { id: "redo", label: "Redo", icon: "redo", shortcut: "Ctrl+Shift+Z", disabled: !state.canRedo },
          ],
        },
      ],
    },
    {
      id: "analysis",
      label: "Analysis",
      groups: [
        {
          id: "run",
          label: "Run",
          commands: [
            {
              id: "analyse",
              label: "Run analysis",
              icon: "power-flow",
              shortcut: "F5",
              tooltip: "Diagnostics, power flow and short circuit with the project's simulation settings",
              disabled: offline || state.running,
            },
            {
              id: "rules-check",
              label: "Rules check",
              icon: "check",
              disabled: offline || state.running || !state.hasResults,
            },
            { id: "cancel", label: "Cancel", icon: "stop", disabled: !state.running },
          ],
        },
        {
          id: "export",
          label: "Export",
          commands: [
            { id: "export-drawing", label: "Drawing PDF", icon: "export", disabled: offline || state.running },
            {
              id: "export-report",
              label: "Report",
              icon: "file",
              tooltip: "Project report (HTML and PDF); needs current results",
              disabled: offline || state.running || !state.hasResults,
            },
            {
              id: "export-network",
              label: "Network JSON",
              icon: "export",
              tooltip: "pandapower network; needs current results",
              disabled: offline || state.running || !state.hasResults,
            },
          ],
        },
      ],
    },
    {
      id: "view",
      label: "View",
      groups: [
        {
          id: "panels",
          label: "Panels",
          commands: [
            { id: "toggle-left", label: "Sheets", icon: "panel-left", pressed: state.showLeft },
            { id: "toggle-right", label: "Inspector", icon: "panel", pressed: state.showRight },
            { id: "toggle-bottom", label: "Messages", icon: "panel-bottom", pressed: state.showBottom },
          ],
        },
        {
          id: "zoom",
          label: "Zoom",
          commands: [
            { id: "zoom-in", label: "Zoom in", icon: "zoom-in", shortcut: "Ctrl++" },
            { id: "zoom-out", label: "Zoom out", icon: "zoom-out", shortcut: "Ctrl+-" },
            { id: "zoom-fit", label: "Fit sheet", icon: "expand", shortcut: "Ctrl+0" },
          ],
        },
        {
          id: "appearance",
          label: "Appearance",
          commands: [
            { id: "toggle-theme", label: state.dark ? "Light theme" : "Dark theme", icon: state.dark ? "sun" : "moon" },
            { id: "settings", label: "Settings", icon: "settings" },
          ],
        },
      ],
    },
    {
      id: "help",
      label: "Help",
      groups: [
        {
          id: "help",
          label: "Help",
          commands: [
            { id: "help", label: "Documentation", icon: "help", shortcut: "F1" },
            { id: "about", label: "About", icon: "info" },
          ],
        },
      ],
    },
  ];
}
