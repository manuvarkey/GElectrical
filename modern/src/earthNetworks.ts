// SPDX-License-Identifier: GPL-3.0-or-later
// Earth networks in the earthing overlay (ADR 0047 §7): the labels of the
// connection points. The networks and their members come from the backend
// (`earthnetworks.overlay`); nothing is worked out here.
import type { EarthNetworkMark } from "./services/types";

const POINT_NAMES: Record<EarthNetworkMark["point"], string> = {
  neutral: "System earth (neutral)",
  body: "Substation earth (body)",
  busbar: "Busbar earth",
  return: "LV return earth",
};

/** Badge designation from the backend: RB, RE, RA or PE; "E" when the voltage is unknown. A three-winding transformer adds the winding (`LV RB`). */
export function networkPointLabel(mark: EarthNetworkMark): string {
  const label = mark.designation ?? "E";
  return mark.winding ? `${mark.winding.toUpperCase()} ${label}` : label;
}

export function networkPointName(mark: EarthNetworkMark): string {
  const name = POINT_NAMES[mark.point];
  const designation = mark.designation ? ` ${mark.designation}` : "";
  return mark.winding ? `${name}${designation} (${mark.winding.toUpperCase()} winding)` : `${name}${designation}`;
}
