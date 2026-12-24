// SPDX-License-Identifier: GPL-3.0-or-later
// The Design tab of the ribbon (ADR 0080). Commands that start with
// "design-" are handled by useEarthingDesign.
import type { EuiIconName } from "@kavilgroup/engineering-ui/icons";
import type { EuiRibbonCommand, EuiRibbonTab } from "@kavilgroup/engineering-ui";
import type { PlanTool } from "./plan";
import type { DesignTypes, LayoutDetail, LayoutList, MapKind } from "./types";

export interface DesignRibbonState {
  connected: boolean;
  running: boolean;
  editable: boolean;
  types: DesignTypes | null;
  list: LayoutList | null;
  layout: LayoutDetail | null;
  network: string | null;
  tool: PlanTool;
  selected: number;
  copied: number;
  map: MapKind | null;
  /** The 3D view is shown. */
  space: boolean;
}

const MAP_TOOLTIPS: Record<MapKind, string> = {
  potential: "Voltage of the ground surface to remote earth",
  touch: "Voltage between connected metal and the ground within reach of it",
  step: "Voltage between two points of the ground 1 m apart",
};

export function designRibbonTab(state: DesignRibbonState): EuiRibbonTab {
  const { layout, list, tool } = state;
  const blocked = !state.connected || !state.editable;
  const noLayout = blocked || !layout;
  const free = list?.free_networks ?? [];

  const electrodes = (state.types?.electrodes ?? []).map((item): EuiRibbonCommand => {
    const pressed =
      (tool.mode === "place" && tool.type === item.type) ||
      (tool.mode === "draw" && tool.what === "strip" && item.drawn);
    return {
      id: `design-draw-${item.type}`,
      label: item.name,
      icon: item.icon as EuiIconName,
      tooltip: item.tooltip,
      pressed,
      disabled: noLayout,
    };
  });
  const outlines = (state.types?.outlines ?? []).map((item): EuiRibbonCommand => ({
    id: `design-outline-${item.kind}`,
    label: item.name,
    icon: "outline",
    small: true,
    pressed: tool.mode === "draw" && tool.what === "outline" && tool.kind === item.kind,
    disabled: noLayout,
    tooltip:
      item.kind === "area"
        ? "Draw an area in which the touch voltage is checked everywhere"
        : `Draw the outline of ${item.kind === "equipment" ? "equipment" : `a ${item.name.toLowerCase()}`} corner by corner`,
  }));

  return {
    id: "design",
    label: "Design",
    groups: [
      {
        id: "design-module",
        label: "Module",
        commands: [
          {
            id: "design-module",
            label: "Design module",
            icon: "ground",
            options: [{ value: "earthing", label: "Earthing" }],
            value: "earthing",
            tooltip: "Design module that is shown",
          },
          {
            id: "design-data",
            label: "Design data",
            icon: "settings",
            disabled: noLayout,
            tooltip: "Soil, fault duration, limits and earth currents of the layout",
          },
        ],
      },
      {
        id: "design-networks",
        label: "Earth networks",
        commands: [
          {
            id: "design-network",
            label: "Active network",
            icon: "ground",
            options: (layout?.networks ?? []).map((item) => ({ value: item.uid, label: item.name })),
            value: state.network ?? undefined,
            disabled: noLayout || !layout.networks.length,
            tooltip: "Active earth network: new electrodes belong to it",
          },
          {
            id: "design-add-network",
            label: "Add to plan",
            icon: "plus",
            options: free.map((item) => ({ value: item.uid, label: item.name })),
            disabled: noLayout || !free.length,
            tooltip: free.length
              ? "Add an earth network of the project to this layout. Its resistance is then calculated here"
              : "Every earth network of the project is in a layout. Add one with Earth networks",
          },
          {
            id: "earth-networks",
            label: "Earth networks",
            icon: "edit",
            disabled: !state.connected,
            tooltip: "Earth electrodes of the project and their resistance to remote earth",
          },
        ],
      },
      { id: "design-electrodes", label: "Electrodes", commands: electrodes },
      { id: "design-outlines", label: "Outlines", commands: outlines },
      {
        id: "design-edit",
        label: "Edit",
        commands: [
          {
            id: "design-copy",
            label: "Copy",
            icon: "copy",
            small: true,
            shortcut: "Ctrl+C",
            disabled: noLayout || !state.selected,
          },
          {
            id: "design-paste",
            label: "Paste",
            icon: "paste",
            small: true,
            shortcut: "Ctrl+V",
            disabled: noLayout || !state.copied,
            tooltip: "Place a copy. Electrodes of one earth network go to the active earth network",
          },
          {
            id: "design-delete",
            label: "Delete",
            icon: "trash",
            small: true,
            danger: true,
            shortcut: "Delete",
            disabled: noLayout || !state.selected,
          },
        ],
      },
      {
        id: "design-run",
        label: "Calculate",
        commands: [
          {
            id: "design-solve",
            label: "Calculate",
            icon: "calculate",
            disabled: noLayout || !layout.electrodes.length || state.running,
            tooltip: "Work out the earth resistances of the layout and write them to the earth networks of the project",
          },
          {
            id: "cancel",
            label: "Cancel",
            icon: "stop",
            disabled: !state.running,
            whileBusy: true,
            tooltip: "Stop the running calculation",
          },
        ],
      },
      {
        id: "design-view",
        label: "Show",
        commands: [
          {
            id: "design-3d",
            label: "3D view",
            icon: "cube",
            pressed: state.space,
            disabled: !layout,
            tooltip: "Show the electrodes below the ground and the voltage above it, in place of the plan",
          },
          ...(state.types?.maps ?? []).map((item): EuiRibbonCommand => ({
            id: `design-map-${item.kind}`,
            label: item.name,
            icon: "contour",
            small: true,
            pressed: state.map === item.kind,
            disabled: !layout,
            tooltip: MAP_TOOLTIPS[item.kind],
          })),
        ],
      },
    ],
  };
}
