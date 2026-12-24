// SPDX-License-Identifier: GPL-3.0-or-later
// Earth networks in the earthing overlay (ADR 0047 §7): the names of the
// connection points. The networks, their members and badges come from the backend
// (`earthnetworks.overlay`); nothing is worked out here.
import type { EarthNetworkMark } from "./services/types";

const POINT_NAMES: Record<EarthNetworkMark["point"], string> = {
  neutral: "System earth (neutral)",
  body: "Substation earth (body)",
  busbar: "Busbar earth",
  return: "LV return earth",
};

export function networkPointName(mark: EarthNetworkMark): string {
  const name = POINT_NAMES[mark.point];
  const designation = mark.designation ? ` ${mark.designation}` : "";
  return mark.winding ? `${name}${designation} (${mark.winding.toUpperCase()} winding)` : `${name}${designation}`;
}
