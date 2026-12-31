// SPDX-License-Identifier: GPL-3.0-or-later
// The Design tab of the ribbon (ADR 0080). Commands that start with
// "design-" are handled by useEarthingDesign.
import type { EuiIconName } from "@kavilgroup/engineering-ui/icons";
import type { EuiRibbonCommand, EuiRibbonTab } from "@kavilgroup/engineering-ui";
import type { DesignTypes, LayoutDetail, LayoutList, MapKind } from "./types";

export interface DesignRibbonState {
  connected: boolean;
  running: boolean;
  editable: boolean;
  types: DesignTypes | null;
  list: LayoutList | null;
  layout: LayoutDetail | null;
  selected: number;
  copied: number;
  map: MapKind | null;
  /** The results panel is open. */
  results: boolean;
  /** The 3D view is shown. */
  space: boolean;
  grid: boolean;
  lines: boolean;
  /** The lower soil layer is shown in the 3D view. */
  soil: boolean;
  /** The current density of the elements is shown in the 3D view. */
  density: boolean;
  /** Outlines are drawn as thin lines only. */
  plain: boolean;
  /** The voltages along a line are shown, or its line is being drawn. */
  profile: boolean;
}

const MAPS: Record<MapKind, { icon: EuiIconName; tooltip: string }> = {
  potential: { icon: "surface-potential", tooltip: "Voltage of the ground surface to remote earth" },
  touch: {
    icon: "touch-voltage",
    tooltip: "Voltage between connected metal and the ground within reach of it",
  },
  step: { icon: "step-voltage", tooltip: "Voltage between two points of the ground 1 m apart" },
};

export function designRibbonTab(state: DesignRibbonState): EuiRibbonTab {
  const { layout, list } = state;
  const blocked = !state.connected || !state.editable;
  const noLayout = blocked || !layout;
  const layered = !!layout && layout.soil.layer_depth !== null;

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
            choice: "switch",
            options: [
              {
                value: "earthing",
                label: "Earthing",
                icon: "ground",
                detail: "Electrodes, earth resistances, touch and step voltage",
              },
            ],
            value: "earthing",
            tooltip: "Design module that is shown",
          },
        ],
      },
      {
        id: "design-layouts",
        label: "Layout",
        commands: [
          {
            id: "design-layout",
            label: "Layout",
            icon: "sheet",
            choice: "switch",
            options: (list?.layouts ?? []).map((item) => ({
              value: item.uid,
              label: item.name,
              icon: "sheet",
              detail: item.current ? "Calculated" : item.solved ? "Out of date" : "Not calculated",
            })),
            value: layout?.uid,
            disabled: !list?.layouts.length,
            tooltip: "Layout that is shown",
          },
          {
            id: "design-new-layout",
            label: "New layout",
            icon: "plus",
            disabled: blocked,
            tooltip:
              "Add an empty layout for earths that affect each other through the soil, drawn to scale.\nDraw unrelated earths in separate layouts.\nCopy or delete layouts on the Layouts tab of the left panel.",
          },
          {
            id: "design-data",
            label: "Design data",
            icon: "settings",
            disabled: noLayout,
            tooltip: "Soil, fault duration, limits and earth currents of the layout",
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
            keepLabel: true,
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
        id: "design-results",
        label: "Results",
        commands: [
          {
            id: "design-results",
            label: "Summary",
            icon: "rows",
            pressed: state.results,
            disabled: !layout,
            tooltip: "Panel over the drawing with the earth resistances, the highest voltage and its limit",
          },
          ...(state.types?.maps ?? []).map((item): EuiRibbonCommand => ({
            id: `design-map-${item.kind}`,
            label: item.name,
            icon: MAPS[item.kind].icon,
            keepLabel: true,
            pressed: state.map === item.kind,
            disabled: !layout,
            tooltip: MAPS[item.kind].tooltip,
          })),
          {
            id: "design-density",
            label: "Current density",
            icon: "current-density",
            keepLabel: true,
            pressed: state.density,
            disabled: !layout,
            tooltip: "Current into the soil for each square metre of each piece of the electrodes, in the 3D view",
          },
          {
            id: "design-profile",
            label: "Along a line",
            icon: "voltage-profile",
            keepLabel: true,
            pressed: state.profile,
            disabled: !layout,
            tooltip: "Surface potential, touch and step voltage along a line that you draw on the plan",
          },
        ],
      },
      {
        id: "design-view",
        label: "View",
        commands: [
          {
            id: "design-3d",
            label: "3D view",
            icon: "cube",
            pressed: state.space,
            disabled: !layout,
            tooltip: "Show the electrodes below the ground and the voltage above it, in place of the plan",
          },
          {
            id: "design-soil",
            label: "Soil layers",
            icon: "layers",
            small: true,
            pressed: state.soil && state.space && layered,
            disabled: !state.space || !layered,
            tooltip: layered
              ? "Show in the 3D view where the lower soil layer starts. Electrodes are darker below it."
              : "For a layout with soil in two layers, which is chosen in its design data",
          },
          {
            id: "design-plain",
            label: "Plain outlines",
            icon: "outline",
            small: true,
            pressed: state.plain,
            tooltip:
              "Buildings, equipment, fences and areas as thin lines only, without names.\nOn by itself while a result is shown in colour.",
          },
          {
            id: "design-lines",
            label: "Contour lines",
            icon: "contour-lines",
            small: true,
            pressed: state.lines,
            tooltip: "Lines of equal voltage with their values",
          },
          {
            id: "design-grid",
            label: "Grid",
            icon: "grid",
            small: true,
            pressed: state.grid,
            tooltip: "Show the grid. Points snap to it also when it is hidden",
          },
        ],
      },
    ],
  };
}
