// SPDX-License-Identifier: GPL-3.0-or-later
// Earth networks in the earthing overlay (ADR 0047 §7): the labels of the
// connection points. The networks and their members come from the backend
// (`earthnetworks.overlay`); nothing is worked out here.
import type { EarthNetworkMark } from "./services/types";

const POINT_LABELS: Record<EarthNetworkMark["point"], string> = {
  neutral: "N",
  body: "RE",
  busbar: "E",
};

const POINT_NAMES: Record<EarthNetworkMark["point"], string> = {
  neutral: "Neutral earth",
  body: "Substation earth RE",
  busbar: "Busbar earth",
};

/** Short badge text: `N`, `RE`, `E`; a three-winding transformer adds the winding (`LV N`). */
export function networkPointLabel(mark: EarthNetworkMark): string {
  const label = POINT_LABELS[mark.point];
  return mark.winding ? `${mark.winding.toUpperCase()} ${label}` : label;
}

export function networkPointName(mark: EarthNetworkMark): string {
  const name = POINT_NAMES[mark.point];
  return mark.winding ? `${name} (${mark.winding.toUpperCase()} winding)` : name;
}
