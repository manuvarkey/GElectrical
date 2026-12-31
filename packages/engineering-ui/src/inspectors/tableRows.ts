// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Manu Varkey
//
// Rows of a table field as they are typed, and the reading of rows pasted from
// a spreadsheet. The host checks the values; here text stays text.
import { parsePlainNumber, rawNumberText } from "../controls/numberText";
import type { EuiFieldValue, EuiTableColumn, EuiTableRow } from "./types";

/** A row being edited: the text of each cell, or a boolean in a yes/no column. Editable columns only. */
export type RowCells = Record<string, string | boolean>;

export const isNumber = (column: EuiTableColumn) =>
  !column.selection_list?.length && (column.type === "int" || column.type === "float");

export const isEditable = (column: EuiTableColumn) => column.editable !== false;

export function cellsOf(row: EuiTableRow, columns: EuiTableColumn[]): RowCells {
  return Object.fromEntries(
    columns.filter(isEditable).map((column) => [column.code, cellOf(row[column.code], column)]),
  );
}

function cellOf(value: EuiFieldValue | undefined, column: EuiTableColumn): string | boolean {
  if (column.type === "bool") return Boolean(value);
  return typeof value === "number" ? rawNumberText(value) : String(value ?? "");
}

/** An empty row with the default values of the columns. */
export function newRow(columns: EuiTableColumn[]): RowCells {
  return cellsOf(Object.fromEntries(columns.map((column) => [column.code, column.default ?? null])), columns);
}

/** The row for the host: plain numbers as numbers, anything else as it was typed. */
export function valuesOf(cells: RowCells, columns: EuiTableColumn[]): EuiTableRow {
  return Object.fromEntries(
    columns.filter(isEditable).map((column) => {
      const cell = cells[column.code]!;
      return [column.code, typeof cell === "string" && isNumber(column) ? (parsePlainNumber(cell) ?? cell) : cell];
    }),
  );
}

/** Every number and choice of the row has a value. */
export function isComplete(cells: RowCells, columns: EuiTableColumn[]): boolean {
  return columns
    .filter((column) => isEditable(column) && (isNumber(column) || column.selection_list?.length))
    .every((column) => String(cells[column.code]).trim() !== "");
}

/** Two values are the same. The host may have rounded a number, so its last digits do not count. */
function sameValue(a: EuiFieldValue | undefined, b: EuiFieldValue | undefined): boolean {
  if (typeof a === "number" && typeof b === "number")
    return Math.abs(a - b) <= 1e-6 * Math.max(Math.abs(a), Math.abs(b));
  return a === b;
}

export function sameRow(a: RowCells | undefined, b: RowCells | undefined, columns: EuiTableColumn[]): boolean {
  if (!a || !b) return false;
  const [first, second] = [valuesOf(a, columns), valuesOf(b, columns)];
  return Object.keys(first).every((code) => sameValue(first[code], second[code]));
}

export function sameRows(a: RowCells[], b: RowCells[], columns: EuiTableColumn[]): boolean {
  return a.length === b.length && a.every((row, index) => sameRow(row, b[index], columns));
}

/** Rows of a copied block, or null for a single value: that one goes into the cell as usual. */
export function parseBlock(text: string): string[][] | null {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const rows = lines.map((line) => line.split("\t").map((cell) => cell.trim())).filter((row) => row.some(Boolean));
  return rows.length > 1 || (rows[0]?.length ?? 0) > 1 ? rows : null;
}

/** What a pasted block means for the columns it goes to, or why it cannot be read. */
export type PastedBlock = { rows: string[][]; notice?: string } | { problem: string };

/**
 * Reads the numbers of a pasted block. A spreadsheet copies numbers as they are
 * shown, so a comma can be the decimal sign or separate thousands. Commas alone
 * are read as decimal signs, and the notice says so. With commas and points
 * together, or two commas in a number, the meaning is open: nothing is guessed.
 */
export function readBlock(block: string[][], columns: EuiTableColumn[]): PastedBlock {
  const width = Math.max(...block.map((row) => row.length));
  if (width > columns.length) {
    return {
      problem: `Nothing was pasted: the copied rows have ${width} columns, but only ${columns.length} can be filled from here.`,
    };
  }
  const numeric = (index: number) => isNumber(columns[index]!);
  const numbers = block.flatMap((row) => row.filter((_cell, index) => numeric(index)));
  const commas = numbers.filter((cell) => /^[-+\d.,\s]*,[-+\d.,\s]*$/.test(cell));
  if (!commas.length) return { rows: block };
  if (numbers.some((cell) => cell.includes(".")) || commas.some((cell) => cell.split(",").length > 2)) {
    return {
      problem:
        "Nothing was pasted: it is not clear whether the commas in the copied numbers are decimal signs. " +
        "Copy the numbers without separators for thousands.",
    };
  }
  const point = (cell: string) => cell.replace(",", ".");
  return {
    rows: block.map((row) => row.map((cell, index) => (numeric(index) && commas.includes(cell) ? point(cell) : cell))),
    notice: `Commas were read as decimal signs: ${commas[0]} as ${point(commas[0]!)}.`,
  };
}
