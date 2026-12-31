// SPDX-License-Identifier: MIT
import type { EuiFieldSchema, EuiTableColumn, EuiTableRow } from "../../src/inspectors/types";

export const tableColumns: EuiTableColumn[] = [
  { code: "use", type: "bool", caption: "Use", default: true, dims: true, tooltip: "Rows that are off do not count." },
  { code: "length", type: "float", caption: "Length", unit: "m", minimum: 0.1, maximum: 1000 },
  { code: "mass", type: "float", caption: "Mass", unit: "kg", minimum: 0.001, maximum: 1000 },
  { code: "share", type: "float", caption: "Per metre", unit: "kg/m", decimal: 2, editable: false },
];

const values: [boolean, number, number][] = [
  [true, 1, 2.4],
  [true, 2, 4.9],
  [false, 4, 14],
  [true, 8, 19.4],
];

export const tableRows: EuiTableRow[] = values.map(([use, length, mass]) => ({
  use,
  length,
  mass,
  share: mass / length,
}));

export function tableField(rows = tableRows, columns = tableColumns): EuiFieldSchema {
  return { code: "samples", type: "table", caption: "Samples", table: { columns, rows, max_rows: 100 } };
}

/** A stand-in host: takes the rows, or says what is wrong at each cell. */
export function checkRows(rows: EuiTableRow[]): { rows: EuiTableRow[] } | { errors: Record<string, string> } {
  const errors: Record<string, string> = {};
  rows.forEach((row, index) => {
    for (const code of ["length", "mass"]) {
      const value = row[code];
      const name = code === "length" ? "Length" : "Mass";
      if (typeof value !== "number") errors[`samples[${index}].${code}`] = `${name}: expected a number`;
      else if (value <= 0) errors[`samples[${index}].${code}`] = `${name}: must be more than 0`;
    }
  });
  if (Object.keys(errors).length) return { errors };
  return { rows: rows.map((row) => ({ ...row, share: (row.mass as number) / (row.length as number) })) };
}
