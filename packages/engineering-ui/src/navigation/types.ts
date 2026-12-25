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
  /** Main command of the tab: filled with the accent colour (one for each tab). */
  primary?: boolean;
  /** Never collapse to an icon-only button when space runs out. */
  keepLabel?: boolean;
  /**
   * Small icon button with its caption beside it; consecutive small commands
   * stack three high in one column of the group.
   */
  small?: boolean;
  /** Stays enabled while the ribbon is busy (for example Cancel of a running job). */
  whileBusy?: boolean;
  /**
   * Choice command: the button shows the label of the chosen option and opens
   * a menu of the options; a choice is reported with `select` (not `command`).
   */
  options?: EuiRibbonOption[];
  /** Chosen option of a choice command. */
  value?: string;
  /**
   * Look of a choice command. `switch`: a framed button that shows what is
   * open now, for changing to another one. `add`: a plus sign and a dashed
   * frame, for a list of things to add. Without it a plain large button.
   */
  choice?: "switch" | "add";
  /**
   * Status item instead of a command: a tinted panel with a tone dot, the
   * label as the state and `details` below it. It is not a button (no
   * hover, focus or press) and is announced politely when it changes; the
   * icon is not shown.
   */
  status?: EuiRibbonStatusTone;
  /** Lines under the label of a status item (for example the access mode and a count). */
  details?: string[];
}

/** Option of a choice command. */
export interface EuiRibbonOption {
  value: string;
  label: string;
  /** Shown before the label. */
  icon?: EuiIconName;
  /** Second line of the option. */
  detail?: string;
  disabled?: boolean;
}

export type EuiRibbonStatusTone = "neutral" | "info" | "success" | "warning" | "danger";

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
