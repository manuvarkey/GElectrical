// SPDX-License-Identifier: GPL-3.0-or-later
// Queries and jobs of the earthing design module. Commands go through
// `editor.run`, as every other change of the project.
import type { BackendClient } from "../services/backend";
import type { JobStarted } from "../services/types";
import type {
  DesignTypes,
  ElementMesh,
  FaultList,
  FieldValues,
  FloatingElectrode,
  LayoutDetail,
  LayoutList,
  MapKind,
  PlanPoint,
} from "./types";

export function earthingDesignClient(client: BackendClient) {
  return {
    types: (session: string) => client.request<DesignTypes>("earthing_design.types", {}, session),
    layouts: (session: string) => client.request<LayoutList>("earthing_design.layouts", {}, session),
    layout: (session: string, layout: string) =>
      client.request<LayoutDetail>("earthing_design.layout", { layout }, session),
    faults: (session: string, layout: string) =>
      client.request<FaultList>("earthing_design.faults", { layout }, session),
    shape: (session: string, type: string, values: FieldValues) =>
      client.request<FloatingElectrode>("earthing_design.shape", { type, values }, session),
    solve: (session: string, layout: string) =>
      client.request<JobStarted>("earthing_design.solve", { layout }, session),
    map: (session: string, layout: string, kind: MapKind, network: string | null) =>
      client.request<JobStarted>("earthing_design.map", { layout, kind, network }, session),
    outlines: (session: string, layout: string) =>
      client.request<JobStarted>("earthing_design.outlines", { layout }, session),
    profile: (session: string, layout: string, start: PlanPoint, end: PlanPoint) =>
      client.request<JobStarted>("earthing_design.profile", { layout, start, end }, session),
    mesh: (session: string, layout: string) => client.request<ElementMesh>("earthing_design.mesh", { layout }, session),
    jobResult: async <T>(session: string, job: string) => (await client.job(session, job)).result as T,
  };
}
