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
  /** Any stored results, also stale or incomplete ones (Clear results). */
  anyResults?: boolean;
  /** Legacy action descriptions of the next undo and redo (B25). */
  undoText?: string;
  redoText?: string;
  /** Elements selected on the drawing (result nodes excluded). */
  selected?: number;
  /** One cross-reference element selected. */
  referenceSelected?: boolean;
  /** An assembly in the selection. */
  assemblySelected?: boolean;
  /** The active sheet is not the first one. */
  canDeleteSheet?: boolean;
  /** A placing tool or wire is active. */
  drawing?: string;
  /** The backend has MCP support (mcp.status answered). */
  mcpAvailable?: boolean;
  mcpRunning?: boolean;
  /** AI changes of the active document since the last review. */
  aiChanges?: number;
  /** The AI changes list is shown in the bottom panel. */
  aiPanel?: boolean;
}

export function ribbonTabs(state: RibbonState): EuiRibbonTab[] {
  const offline = !state.connected;
  const selected = state.selected ?? 0;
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
          id: "project",
          label: "Project",
          commands: [
            {
              id: "project-settings",
              label: "Project settings",
              icon: "settings",
              disabled: offline,
              tooltip: "Information, simulation, report and rules check settings of the project",
            },
            {
              id: "load-profiles",
              label: "Load profiles",
              icon: "chart",
              disabled: offline,
              tooltip: "Daily load profiles used by time series analysis",
            },
          ],
        },
        {
          id: "edit",
          label: "Edit",
          commands: [
            {
              id: "undo",
              label: "Undo",
              icon: "undo",
              shortcut: "Ctrl+Z",
              disabled: !state.canUndo,
              tooltip: state.canUndo && state.undoText ? state.undoText : undefined,
            },
            {
              id: "redo",
              label: "Redo",
              icon: "redo",
              shortcut: "Ctrl+Shift+Z",
              disabled: !state.canRedo,
              tooltip: state.canRedo && state.redoText ? state.redoText : undefined,
            },
          ],
        },
      ],
    },
    {
      id: "drawing",
      label: "Drawing",
      groups: [
        {
          id: "clipboard",
          label: "Clipboard",
          commands: [
            { id: "cut", label: "Cut", icon: "cut", shortcut: "Ctrl+X", disabled: offline || !selected },
            { id: "copy", label: "Copy", icon: "copy", shortcut: "Ctrl+C", disabled: offline || !selected },
            { id: "paste", label: "Paste", icon: "paste", shortcut: "Ctrl+V", disabled: offline },
          ],
        },
        {
          id: "draw",
          label: "Draw",
          commands: [
            {
              id: "wire",
              label: "Wire",
              icon: "wire",
              shortcut: "Ctrl+W",
              disabled: offline,
              pressed: state.drawing === "wire",
              tooltip: "Draw a wire: click points, finish on a port, with a double click or Enter",
            },
            { id: "rotate", label: "Rotate", icon: "rotate", shortcut: "R", disabled: offline || selected !== 1 },
            { id: "delete", label: "Delete", icon: "trash", shortcut: "Delete", disabled: offline || !selected },
            { id: "select-all", label: "Select all", icon: "pointer", shortcut: "Ctrl+A", disabled: offline },
          ],
        },
        {
          id: "assembly",
          label: "Assembly",
          commands: [
            { id: "group", label: "Group", icon: "group", shortcut: "Ctrl+G", disabled: offline || !selected },
            { id: "ungroup", label: "Ungroup", icon: "ungroup", disabled: offline || !state.assemblySelected },
          ],
        },
        {
          id: "references",
          label: "References",
          commands: [
            {
              id: "link-references",
              label: "Link",
              icon: "link",
              disabled: offline || !state.referenceSelected,
              tooltip: "Link the selected cross reference with cross references on other sheets",
            },
            { id: "renumber", label: "Renumber", icon: "renumber", disabled: offline },
          ],
        },
        {
          id: "sheet",
          label: "Sheet",
          commands: [
            { id: "add-sheet", label: "New sheet", icon: "sheet", shortcut: "Ctrl+Shift+N", disabled: offline },
            {
              id: "remove-sheet",
              label: "Delete sheet",
              icon: "trash",
              disabled: offline || !state.canDeleteSheet,
              danger: true,
            },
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
              tooltip: "Analysis settings, then diagnostics, power flow and short circuit",
              disabled: offline || state.running,
            },
            {
              id: "rules-check",
              label: "Rules check",
              icon: "check",
              tooltip: "Electrical rules check; needs power flow and both short circuit calculations",
              disabled: offline || state.running || !state.hasResults,
            },
            {
              id: "clear-results",
              label: "Clear results",
              icon: "eraser",
              tooltip: "Removes the analysis results and node markers",
              disabled: offline || state.running || !state.anyResults,
            },
            { id: "cancel", label: "Cancel", icon: "stop", disabled: !state.running },
          ],
        },
        {
          id: "protection",
          label: "Protection",
          commands: [
            {
              id: "coordination",
              label: "Coordinate",
              icon: "chart",
              disabled: offline || !selected,
              tooltip: "Time-current coordination of the selected protection devices, cables, transformers and nodes",
            },
          ],
        },
        {
          id: "export",
          label: "Export",
          commands: [
            { id: "export-drawing", label: "Drawing PDF", icon: "export", disabled: offline || state.running },
            {
              id: "print",
              label: "Print",
              icon: "print",
              shortcut: "Ctrl+P",
              tooltip: "Opens the drawing PDF in the system viewer for printing",
              disabled: offline || state.running,
            },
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
      id: "assistant",
      label: "Assistant",
      groups: [
        {
          id: "mcp",
          label: "MCP server",
          commands: [
            {
              id: "mcp-toggle",
              label: state.mcpRunning ? "Stop server" : "Start server",
              icon: state.mcpRunning ? "stop" : "play",
              pressed: !!state.mcpRunning,
              disabled: offline || !state.mcpAvailable,
              tooltip: state.mcpRunning
                ? "Stop the local MCP server; assistants lose access"
                : "Let AI assistants on this computer read (and, if allowed, edit) the open project",
            },
            {
              id: "mcp-settings",
              label: "MCP settings",
              icon: "settings",
              disabled: offline || !state.mcpAvailable,
              tooltip: "Enable the server, access mode, port, connection token and skill library",
            },
          ],
        },
        {
          id: "review",
          label: "Review",
          commands: [
            {
              id: "ai-changes",
              label: state.aiChanges ? `AI changes (${state.aiChanges})` : "AI changes",
              icon: "edit",
              pressed: !!state.aiPanel,
              disabled: offline,
              tooltip: "Changes made by AI assistants since the last review; each can be undone",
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
            {
              id: "toggle-left",
              label: "Elements",
              icon: "panel-left",
              pressed: state.showLeft,
              tooltip: "Show or hide the elements and sheets panel",
            },
            {
              id: "toggle-right",
              label: "Inspector",
              icon: "panel",
              pressed: state.showRight,
              tooltip: "Show or hide the properties and results panel",
            },
            {
              id: "toggle-bottom",
              label: "Messages",
              icon: "panel-bottom",
              pressed: state.showBottom,
              tooltip: "Show or hide the messages panel",
            },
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
            { id: "shortcuts", label: "Shortcuts", icon: "keyboard", shortcut: "Ctrl+?" },
            { id: "about", label: "About", icon: "info" },
          ],
        },
      ],
    },
  ];
}
