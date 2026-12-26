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
          showPoints: true,
          fill: "above",
          points: [
            [43, 3600],
            [113, 10],
            [3570, 0.01],
          ],
        },
        {
          id: "m1",
          group: "cable",
          label: "Start",
          role: "starting",
          showPoints: true,
          points: [
            [30, 3600],
            [30, 5],
            [90, 5],
            [90, 0.01],
          ],
        },
      ],
      markers: [{ id: "limit", label: "Longest time 5 s", badge: "5 s", role: "limit", axis: "y", value: 5 }],
      regions: [
        { from: 18, to: 4030, tone: "ok" },
        { from: 5200, to: 6000, tone: "bad" },
      ],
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
      levels: [
        { id: "k2", group: "cable", label: "k²S² W2", badge: "k²S² W2", value: 1.27e5, from: 43, to: 6000, fill: true },
      ],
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
      levels: [
        { id: "ii", group: "upper", label: "Trip peak Q1", badge: "√2·Ii Q1", value: 2800, from: 2000, to: 6000 },
      ],
    },
  ],
  markers: [
    { id: "max", label: "Ik max = 6 kA", badge: "Ik max = 6 kA", role: "fault-max", axis: "x", value: 6000 },
    { id: "is", label: "Is = 4.03 kA", badge: "Is = 4.03 kA", role: "limit", axis: "x", value: 4030 },
    { id: "min", label: "Ik min = 300 A", badge: "Ik min = 300 A", role: "fault-min", axis: "x", value: 300 },
  ],
  rows: [
    {
      id: "s1",
      label: "Q1 → Q2",
      detail: [
        { label: "Result", value: "Partial selectivity" },
        { label: "Selectivity limit Is", value: "4.03 kA" },
      ],
      selectable: true,
      first: true,
      intervals: [
        { from: 10, to: 18, tone: "none", label: "< Itrip", detail: "Q2 does not trip" },
        { from: 18, to: 4030, tone: "ok", detail: "Selective" },
        { from: 4030, to: 5200, tone: "unknown", detail: "Not proven" },
        { from: 5200, to: 6000, tone: "bad", detail: "Not selective" },
        { from: 6000, to: 1e5, tone: "none", label: "> Ik max", detail: "Above the largest fault" },
      ],
      marks: [4030],
    },
    {
      id: "p1",
      label: "Q2 → W2",
      detail: [{ label: "Result", value: "Protected" }],
      selectable: true,
      first: true,
      intervals: [
        { from: 10, to: 43, tone: "none" },
        { from: 43, to: 6000, tone: "ok", detail: "Protected" },
        { from: 6000, to: 1e5, tone: "none", label: "> Ik max" },
      ],
    },
  ],
};
