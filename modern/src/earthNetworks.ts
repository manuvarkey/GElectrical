// SPDX-License-Identifier: GPL-3.0-or-later
// Display of the earth network overlay (ADR 0047 §7): the colour of each
// network and the labels of the connection points. The networks and their
// members come from the backend (`earthnetworks.overlay`); nothing is
// worked out here.
import type { EarthNetworkMark } from "./services/types";

/** Number of overlay colours (chart tokens); later networks reuse them, the badge text tells them apart. */
export const NETWORK_COLOURS = 8;

export function networkColor(index: number): string {
  return `var(--eui-chart-${(index % NETWORK_COLOURS) + 1})`;
}

const POINT_LABELS: Record<EarthNetworkMark["point"], string> = {
  neutral: "N",
  pe: "PE",
  body: "RE",
  busbar: "E",
};

const POINT_NAMES: Record<EarthNetworkMark["point"], string> = {
  neutral: "Neutral earth",
  pe: "Protective conductor earth",
  body: "Substation earth",
  busbar: "Busbar earth",
};

/** Short badge text: `N`, `PE`, `RE`, `E`; a three-winding transformer adds the winding (`LV N`). */
export function networkPointLabel(mark: EarthNetworkMark): string {
  const label = POINT_LABELS[mark.point];
  return mark.winding ? `${mark.winding.toUpperCase()} ${label}` : label;
}

export function networkPointName(mark: EarthNetworkMark): string {
  const name = POINT_NAMES[mark.point];
  return mark.winding ? `${name} (${mark.winding.toUpperCase()} winding)` : name;
}
