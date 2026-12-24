// SPDX-License-Identifier: MIT
// Hand-made data of the stacked plot: two breakers, a cable and three panels.
import type { EuiPoint, EuiStackedLogData } from "../../src/charts/types";

const band = (start: number, trip: number): EuiPoint[] => [
  [start, 3600],
  [trip * 0.8, 20],
  [trip * 0.8, 0.01],
  [20000, 0.01],
  [20000, 0.02],
  [trip * 1.2, 0.02],
  [trip * 1.2, 40],
  [start * 1.3, 3600],
];

export const stacked: EuiStackedLogData = {
  title: "Feeder study",
  x: { label: "Current", unit: "A", range: [10, 1e5] },
  groups: [
    { id: "upper", label: "Q1 (Breaker)" },
    { id: "lower", label: "Q2 (Breaker)" },
    { id: "cable", label: "W2 (Cable)" },
  ],
  panels: [
    {
      id: "time",
      weight: 1.8,
      y: { label: "Time", unit: "s", range: [0.01, 3600] },
      bands: [
        { id: "q1", group: "upper", label: "Q1", points: band(260, 2500), fadeFrom: 16000 },
        { id: "q1-second", group: "upper", label: "Q1, second position", points: band(450, 4330), faint: true },
        { id: "q2", group: "lower", label: "Q2", points: band(18, 160), fadeFrom: 6000 },
      ],
      series: [
        {
          id: "w2",
          group: "cable",
          label: "W2",
          role: "damage",
          points: [
            [43, 3600],
            [113, 10],
            [3570, 0.01],
          ],
        },
      ],
      markers: [{ id: "limit", label: "Longest time 5 s", role: "limit", axis: "y", value: 5 }],
    },
    {
      id: "energy",
      y: { label: "Let-through", unit: "A²s", range: [1e3, 1e6] },
      bands: [],
      series: [
        {
          id: "e2",
          group: "lower",
          label: "I²t Q2",
          points: [
            [200, 2e3],
            [10000, 6e4],
          ],
        },
      ],
      markers: [],
      levels: [{ id: "k2", group: "cable", label: "k²S² W2", value: 1.27e5, from: 1000, to: 6000 }],
    },
    {
      id: "peak",
      y: { label: "Peak", unit: "A", range: [1e2, 1e5] },
      bands: [],
      series: [
        {
          id: "p2",
          group: "lower",
          label: "Peak Q2",
          points: [
            [100, 140],
            [10000, 5000],
          ],
        },
      ],
      markers: [],
      levels: [{ id: "ii", group: "upper", label: "Trip peak Q1", value: 2800, from: 2000, to: 6000 }],
    },
  ],
  rows: [
    { id: "h1", label: "Selectivity", heading: true },
    {
      id: "s1",
      label: "Q1 → Q2: Partial to 4.03 kA, faults to 6 kA",
      selectable: true,
      intervals: [
        { from: 18, to: 4030, tone: "ok", label: "Selective" },
        { from: 4030, to: 5200, tone: "unknown", label: "Not proven" },
        { from: 5200, to: 6000, tone: "bad", label: "Not selective" },
      ],
      marks: [4030],
      zone: { from: 18, to: 300 },
    },
    { id: "h2", label: "Protection", heading: true },
    {
      id: "p1",
      label: "Q2 → W2: Protected, faults to 6 kA",
      selectable: true,
      intervals: [{ from: 43, to: 6000, tone: "ok", label: "Protected" }],
    },
    { id: "h3", label: "Fault currents", heading: true },
    {
      id: "r1",
      label: "Q2: 300 A to 6 kA",
      thin: true,
      group: "lower",
      intervals: [{ from: 300, to: 6000, tone: "neutral" }],
    },
  ],
  shade: { from: 300, to: 6000 },
};
