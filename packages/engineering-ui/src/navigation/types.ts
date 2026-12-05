// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Manu Varkey
import type { EuiIconName } from "../icons/iconPaths";

export interface EuiRibbonCommand {
  id: string;
  /** Short caption under the icon; also the accessible name. */
  label: string;
  icon: EuiIconName;
  /** Explanatory tooltip. */
  tooltip?: string;
  /** Display form of the shortcut, for example "Ctrl+S". */
  shortcut?: string;
  disabled?: boolean;
  /** Present for toggle commands; reflects the on/off state. */
  pressed?: boolean;
  /** Destructive command (danger colour, with its label kept). */
  danger?: boolean;
  /** Never collapse to an icon-only button when space runs out. */
  keepLabel?: boolean;
  /**
   * Small icon button with its caption beside it; consecutive small commands
   * stack three high in one column of the group.
   */
  small?: boolean;
  /** Stays enabled while the ribbon is busy (for example Cancel of a running job). */
  whileBusy?: boolean;
}

export interface EuiRibbonGroup {
  id: string;
  label: string;
  commands: EuiRibbonCommand[];
}

export interface EuiRibbonTab {
  id: string;
  label: string;
  groups: EuiRibbonGroup[];
  /** Contextual tab (for example a selected element type); shown with an accent. */
  contextual?: boolean;
}

export interface EuiDocumentItem {
  id: string;
  title: string;
  /** File path shown in the flyout; omitted for unsaved documents. */
  path?: string;
  dirty?: boolean;
  /** Tile colour index 1–8; derived from the id when omitted. */
  colour?: number;
}

/** Item of a menu (for example the application menu). */
export interface EuiMenuItem {
  id: string;
  label: string;
  icon?: EuiIconName;
  /** Display form of the shortcut, for example "Ctrl+S". */
  shortcut?: string;
  disabled?: boolean;
  danger?: boolean;
}

/** Menu item or a separator line. */
export type EuiMenuEntry = EuiMenuItem | "separator";

/** Icon button of the header bar, or a separator line. */
export type EuiHeaderAction =
  | {
      id: string;
      /** Accessible name; also the tooltip without `tooltip`. */
      label: string;
      icon: EuiIconName;
      tooltip?: string;
      shortcut?: string;
      disabled?: boolean;
      /** Present for toggle actions; reflects the on/off state. */
      pressed?: boolean;
      /**
       * Accessible name of a button group: consecutive actions with the same
       * group are drawn joined in one frame (for example panel toggles).
       */
      group?: string;
    }
  | "separator";
