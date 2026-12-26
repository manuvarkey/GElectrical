// SPDX-License-Identifier: GPL-3.0-or-later
// Ribbon definition for the shell. Command ids map to handlers in useShell.
import type { EuiRibbonCommand, EuiRibbonGroup, EuiRibbonTab } from "@kavilgroup/engineering-ui";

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
  /** Result nodes selected on the drawing. */
  nodesSelected?: number;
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
  mcpEnabled?: boolean;
  /** Read-only access (false: read and write). */
  mcpReadOnly?: boolean;
  mcpRequests?: number;
  mcpError?: string | null;
  /** Skill sets offered to assistants and the chosen one. */
  skillLibraries?: { id: string; name: string; description?: string }[];
  skillLibrary?: string;
  /** AI changes of the active document since the last review. */
  aiChanges?: number;
  /** The AI changes list is shown in the bottom panel. */
  aiPanel?: boolean;
  /** The earthing systems overlay is shown (ADR 0037). */
  earthing?: boolean;
  /** The results overlay is shown (ADR 0067). */
  results?: boolean;
  /** The Report tab is open: the report takes the place of the drawing (ADR 0083). */
  report?: boolean;
  /** The report settings are shown beside the preview. */
  reportSettings?: boolean;
  /** The preview can be made again (not while the last one is kept). */
  canRefreshReport?: boolean;
}

export function ribbonTabs(state: RibbonState): EuiRibbonTab[] {
  const offline = !state.connected;
  // Shared by the View and Analysis tabs (ADR 0037)
  const overlays: EuiRibbonGroup = {
    id: "overlays",
    label: "Overlays",
    commands: [
      {
        id: "toggle-earthing",
        label: "Earthing",
        icon: "ground",
        pressed: !!state.earthing,
        disabled: offline,
        tooltip:
          "Show the earthing system of every element (TN-S, TN-C, TN-C-S, TT, IT), the earthing zones and the earth networks",
      },
      {
        id: "toggle-results",
        label: "Results",
        icon: "chart",
        pressed: !!state.results,
        // An overlay that is shown can always be switched off
        disabled: offline || !(state.anyResults || state.results),
        tooltip:
          "Show a result on the drawing: voltage drop, loading, short circuit level, selectivity, overvoltage and others; needs an analysis",
      },
    ],
  };
  // Shared by the Home and Report tabs (ADR 0083)
  const drawingOutputs: EuiRibbonCommand[] = [
    {
      id: "export-drawing",
      label: "Drawing PDF",
      icon: "export",
      tooltip: "Exports every sheet of the drawing to a PDF file",
      disabled: offline || state.running,
    },
    {
      id: "print",
      label: "Print",
      icon: "print",
      shortcut: "Ctrl+P",
      tooltip: "Opens the drawing PDF in the system viewer for printing",
      disabled: offline || state.running,
    },
  ];
  /** The report and the network outputs need current results. */
  const noResults = offline || state.running || !state.hasResults;
  const selected = state.selected ?? 0;
  const nodesSelected = state.nodesSelected ?? 0;
  return [
    {
      // Home holds the drawing commands too: editing the drawing is the main task.
      id: "home",
      label: "Home",
      groups: [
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
          ],
        },
        {
          id: "assembly",
          label: "Assembly",
          commands: [
            {
              id: "group",
              label: "Group",
              icon: "group",
              shortcut: "Ctrl+G",
              disabled: offline || !selected,
            },
            {
              id: "ungroup",
              label: "Ungroup",
              icon: "ungroup",
              disabled: offline || !state.assemblySelected,
            },
            {
              id: "save-block",
              label: "Save as block",
              icon: "book",
              disabled: offline || !selected,
              tooltip: "Save the selected elements in your library, to place them again in any project",
            },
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
          id: "clipboard",
          label: "Clipboard",
          commands: [
            { id: "cut", label: "Cut", icon: "cut", small: true, shortcut: "Ctrl+X", disabled: offline || !selected },
            {
              id: "copy",
              label: "Copy",
              icon: "copy",
              small: true,
              shortcut: "Ctrl+C",
              disabled: offline || !selected,
            },
            { id: "paste", label: "Paste", icon: "paste", small: true, shortcut: "Ctrl+V", disabled: offline },
          ],
        },
        {
          id: "edit",
          label: "Edit",
          commands: [
            {
              id: "select-all",
              label: "Select all",
              icon: "pointer",
              small: true,
              shortcut: "Ctrl+A",
              disabled: offline,
            },
            {
              id: "rotate",
              label: "Rotate",
              icon: "rotate",
              small: true,
              shortcut: "R",
              disabled: offline || selected !== 1,
            },
            {
              id: "delete",
              label: "Delete",
              icon: "trash",
              small: true,
              shortcut: "Delete",
              disabled: offline || !selected,
              danger: true,
            },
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
        {
          id: "output",
          label: "Output",
          commands: drawingOutputs,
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
            {
              id: "cancel",
              label: "Cancel",
              icon: "stop",
              disabled: !state.running,
              whileBusy: true,
              tooltip: "Stops the running job after its current stage",
            },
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
              disabled: offline || !(selected || nodesSelected),
              tooltip: "Time-current coordination of the selected protection devices, cables, transformers and nodes",
            },
            {
              id: "protection-path",
              label: "Protection path",
              icon: "power-flow",
              disabled: offline || !selected,
              tooltip:
                "Selects the selected element with the device above that protects it, the next device below and what is between them, and shows their coordination",
            },
          ],
        },
        overlays,
      ],
    },
    {
      id: "report",
      label: "Report",
      groups: [
        {
          id: "report-view",
          label: "Report",
          commands: [
            {
              id: "export-report-pdf",
              label: "Export report",
              icon: "export",
              primary: true,
              keepLabel: true,
              tooltip: "Saves the report as a PDF file; needs current results",
              disabled: noResults,
            },
            {
              id: "export-report-html",
              label: "Report HTML",
              icon: "file",
              tooltip: "Saves the report as one web page; needs current results",
              disabled: noResults,
            },
            {
              id: "toggle-report-settings",
              label: "Settings",
              icon: "panel-left",
              pressed: !!state.reportSettings,
              tooltip: "Show or hide the report settings: cover page, paper, fonts and sections",
            },
            {
              id: "refresh-report",
              label: "Refresh",
              icon: "refresh",
              disabled: offline || !state.canRefreshReport,
              tooltip: "Makes the preview again, for example after a change of the program settings",
            },
          ],
        },
        {
          id: "report-network",
          label: "Network",
          commands: [
            {
              id: "export-network-graph",
              label: "Power graph",
              icon: "power-flow",
              tooltip: "Web page with a graph of the calculated network and its data; needs current results",
              disabled: noResults,
            },
            {
              id: "export-earth-graph",
              label: "Earth graph",
              icon: "ground",
              tooltip:
                "Web page with a graph of the earth network: protective conductors, neutral points and earths with their impedances; needs current results",
              disabled: noResults,
            },
            {
              id: "export-network",
              label: "Network JSON",
              icon: "database",
              tooltip: "Calculated network as a pandapower file; needs current results",
              disabled: noResults,
            },
          ],
        },
        { id: "report-drawing", label: "Drawing", commands: drawingOutputs },
        {
          id: "report-all",
          label: "All",
          commands: [
            {
              id: "export-all",
              label: "Export all",
              icon: "folder",
              tooltip: "Saves the report, graphs, network data and drawing into one folder; needs current results",
              disabled: noResults,
            },
          ],
        },
      ],
    },
    {
      id: "settings",
      label: "Settings",
      groups: [
        {
          id: "project",
          label: "Project",
          commands: [
            {
              id: "project-settings",
              label: "Project settings",
              icon: "settings",
              disabled: offline,
              tooltip: "Information, logo, simulation, report and rules check settings of the project",
            },
            {
              id: "load-profiles",
              label: "Load profiles",
              icon: "chart",
              disabled: offline,
              tooltip: "Daily load profiles used by time series analysis",
            },
            {
              id: "earth-networks",
              label: "Earth networks",
              icon: "ground",
              disabled: offline,
              tooltip: "Earth electrodes of the project and their resistance to remote earth",
            },
          ],
        },
        {
          id: "program",
          label: "Program",
          commands: [
            {
              id: "settings",
              label: "Program settings",
              icon: "palette",
              tooltip: "Defaults of new projects, theme, fonts, library folder and the MCP server",
            },
          ],
        },
        {
          id: "help",
          label: "Help",
          commands: [
            {
              id: "help",
              label: "User manual",
              icon: "help",
              shortcut: "F1",
              tooltip: "Opens the GElectrical documentation",
            },
            { id: "shortcuts", label: "Keyboard shortcuts", icon: "keyboard", shortcut: "Ctrl+?" },
            { id: "about", label: "About", icon: "info", tooltip: "Version, credits and licence of GElectrical" },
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
            { id: "zoom-in", label: "Zoom in", icon: "zoom-in", small: true, shortcut: "Ctrl++" },
            { id: "zoom-out", label: "Zoom out", icon: "zoom-out", small: true, shortcut: "Ctrl+-" },
            { id: "zoom-fit", label: "Fit sheet", icon: "expand", small: true, shortcut: "Ctrl+0" },
          ],
        },
        overlays,
        {
          id: "appearance",
          label: "Appearance",
          commands: [
            { id: "toggle-theme", label: state.dark ? "Light theme" : "Dark theme", icon: state.dark ? "sun" : "moon" },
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
            mcpStatus(state),
            {
              id: "mcp-access",
              label: state.mcpReadOnly ? "Read only" : "Read and write",
              icon: state.mcpReadOnly ? "search" : "edit",
              disabled: offline || !state.mcpAvailable || !!state.mcpRunning,
              tooltip: state.mcpRunning
                ? "Stop the server to change what assistants may do"
                : state.mcpReadOnly
                  ? "Assistants can inspect the project and results; click to also allow edits"
                  : "Assistants can also edit, analyse, save and export; click for read only",
            },
          ],
        },
        {
          id: "mcp-connection",
          label: "Connection",
          commands: [
            {
              id: "mcp-connect",
              label: "Connect",
              icon: "link",
              disabled: offline || !state.mcpAvailable,
              tooltip: "How to connect an AI assistant, with configuration snippets to copy",
            },
            {
              id: "mcp-settings",
              label: "MCP settings",
              icon: "settings",
              disabled: offline || !state.mcpAvailable,
              tooltip: "Enable the server, access mode, port and connection token (program settings)",
            },
          ],
        },
        {
          id: "skills",
          label: "Skills",
          commands: [
            {
              id: "mcp-skill-set",
              label: "Skill set",
              icon: "book",
              keepLabel: true,
              disabled: offline || !state.mcpAvailable || !state.skillLibraries?.length,
              tooltip: "Skills offered to assistants: guidance for the kind of work and the standards used",
              options: (state.skillLibraries ?? []).map((item) => ({ value: item.id, label: item.name })),
              value: state.skillLibrary ?? "",
            },
            {
              id: "mcp-reload-skills",
              label: "Reload skills",
              icon: "refresh",
              small: true,
              disabled: offline || !state.mcpAvailable,
              tooltip: "Reads the skill sets again (after editing files in the skills folder)",
            },
            {
              id: "mcp-skills-folder",
              label: "Skills folder",
              icon: "folder",
              small: true,
              disabled: offline || !state.mcpAvailable,
              tooltip: "Opens the folder of your own skill sets",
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
  ];
}

/** MCP server state as a ribbon status item (a read-out panel, not a button). */
function mcpStatus(state: RibbonState): EuiRibbonCommand {
  const item = (
    label: string,
    status: EuiRibbonCommand["status"],
    details: string[],
    tooltip: string,
  ): EuiRibbonCommand => ({ id: "mcp-status", label, icon: "link", status, details, tooltip });
  if (!state.mcpAvailable) return item("Unavailable", "neutral", ["No MCP support"], "This backend has no MCP server");
  if (state.mcpError) return item("Error", "danger", ["See MCP settings"], state.mcpError);
  if (state.mcpRunning) {
    const access = state.mcpReadOnly ? "Read only" : "Read and write";
    const requests = state.mcpRequests ?? 0;
    const count = `${requests} request${requests === 1 ? "" : "s"}`;
    return item("Running", "success", [access, count], `MCP server running: ${access.toLowerCase()}, ${count}`);
  }
  return state.mcpEnabled
    ? item("Stopped", "neutral", ["Not accepting connections"], "Start the server to let assistants connect")
    : item("Turned off", "neutral", ["Enable in MCP settings"], "Turn the server on in Program settings › MCP server");
}
