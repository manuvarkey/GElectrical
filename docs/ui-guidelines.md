# UI guidelines

Status: **current** rules for the desktop interface (written in Phase 1,
applied since M6).
Navigation: [documentation index](README.md) · [frontend](architecture/frontend.md)
· [EngineeringUI](architecture/engineering-ui.md).

GElectrical should look and behave like a professional engineering desktop
application, not a web dashboard. Visual and interaction references:
GEstimator's modern workspace and Open Planner Studio (OpenAEC tokens and
two-tone icon grammar, used as references only).

## 1. Ownership

- Engineering rules, validation and calculations live in Python. Components
  render backend results and collect input.
- Semantic tokens live in EngineeringUI `theme/tokens.css`; components use
  tokens, never literal colours or ad-hoc sizes.
- Shared behaviour lives in EngineeringUI components or app composables; do not
  copy a component to change one detail.
- Native controls use the shared classes in EngineeringUI `theme/controls.css`
  (*current*): `eui-input`, `eui-search`, `eui-check`, `eui-fieldset`,
  `eui-hint`, `eui-empty`, `eui-kbd`, `eui-table`. Change the shared rule
  before adding a local override; component styles keep only layout (as in
  GEstimator's `style.css`).
- Help text uses `data-tooltip` (shown by `EuiTooltips` on hover and keyboard
  focus, themed), never `title`. The detail adds to the accessible name
  (help text, shortcut); it does not repeat it.
- Single-value choices are `<select class="eui-input">` (themed listbox from
  `EuiDropdowns`; the entries of an option group are indented below its bold
  heading) or `QSelect` in inspectors; both present options the same
  way. Command menus are for commands only, never for picking a value.
- User-facing text describes GElectrical behaviour only; never mention the GTK
  application or implementation references in labels or messages.
- Tooltips of fields, settings and options (*current*; element field
  tooltips in `gelectrical/elementmodel/tooltips.py`, project settings in
  `gelectrical/core/fields.py`) are a short reference to identify what the
  field or option is for, not documentation:
  - One short sentence. Full explanations go in the user manual
    (`docs/features.md`).
  - Each option of a selection on its own line (`<i>Option</i>: meaning`);
    special values the same way (`0: not given`).
  - A blank line only between real paragraphs; no line breaks inside a
    sentence (the tooltip wraps). `EuiTooltips` shows paragraphs with a small
    gap and keeps single line breaks.
  - Never repeat the caption: the tooltip shows it as its heading.
  - No development references (ADR, audit, milestone or backlog numbers);
    cite standards (for example IEC 60364-4-41 Table 41.1) where useful.

## 2. Layout

- **Header bar** (GEstimator title bar, `EuiHeaderBar`; *current*,
  [ADR 0029](decisions/0029-header-bar-and-graph-views.md)): application menu
  (brand button: file, export, settings and help commands), common actions
  (New, Open, Save, Undo, Redo, Run analysis), the project name with the
  unsaved mark, theme and shortcuts buttons and, in the desktop window, the
  window buttons; its empty parts move the window.
- Context-sensitive **ribbon** below the header bar with tabs Home (clipboard,
  editing, drawing, sheet and project commands), Analysis, Design (design
  modules, which take the place of the drawing and side panels while the tab is
  used; Home and Analysis return to the drawing), Assistant, View
  and contextual tabs (for example a selected
  element type). Short captions, icons and explanatory tooltips; measured
  overflow (GEstimator `RibbonToolbar` behaviour). Small commands (icon
  with the caption beside it) stack three high in a column, for example
  Cut, Copy and Paste. The button at the end of the tab strip switches to a
  compact ribbon of one row of icons, kept with the view state
  (`ribbon_compact`). Commands use GEstimator's toolbar hover: square
  corners, an amber tint and a 1 px inset outline (red for destructive
  commands); disabled commands fade to 38 % opacity. File and help
  commands live in the header bar, not in the ribbon.
- **Document rail** at the left edge for open projects (two-letter tiles, dirty
  marker, flyout with name and path, add tile).
- **Left panel**: searchable component palette (grouped like today, advanced
  elements hidden unless enabled), sheet navigator, database browser.
- **Centre**: sheet tabs above the schematic canvas; zoom controls and
  coordinates in the status bar.
- **Right inspector**: Properties, Results and Messages tabs; context-sensitive
  to selection.
- **Bottom panel** (collapsible): messages, diagnostics, rules check, analysis log.
  Rules check messages come in four groups, in this order: Failed (red),
  Warnings (amber), Not checked (neutral; the message names the missing
  data) and Passed (green). *Current.*
- All panels collapse and resize; layout state is remembered per user.
- Start page when no project is open: New, Open, recent projects, recovery
  checkpoints.

## 3. Density, typography and themes

- Compact desktop control sizes (Quasar `dense` everywhere, 24–28 px rows).
- System fonts for interface and tables by default, independently configurable
  (program settings), as in GEstimator. The schematic uses the bundled
  schematic font so screen and PDF match.
- Light, dark and system themes; light and dark equally usable. Schematic
  colours come from tokens (normal, inactive, selected, warning, grid, overlay)
  and the PDF always uses print colours.
- Window styles (*proposed*, ADR 0054): the window can look like GNOME
  (Adwaita), KDE Plasma (Breeze) or Windows 11 (Fluent), or keep the
  program's own amber style; "Match the desktop" is the default. Hover and
  pressed states use the interaction tokens, never a hard-coded amber
  outline. Check new views in every style, light and dark.
- Checkboxes and radios are 16 px, aligned with the first line of a wrapping
  label (`eui-check`); they never inherit text-field sizing.
- Warm amber accent for selection and focus emphasis; semantic green (apply),
  red (destructive), amber (warning), blue (info) with text labels so meaning
  never depends on colour alone.

## 4. Icons

- All icons go through `EuiIcon` from a local SVG set on a 24-unit grid with
  round caps/joins, open line work and at most one accent detail (GEstimator /
  OpenAEC B2 grammar, drawn locally, not copied).
- Element palette icons reuse the existing `gelectrical/icons/*.svg`, restyled
  for both themes.

## 5. Interaction rules

- **Keyboard:** every command has a keyboard path; existing shortcuts are kept
  (`Ctrl+N` new sheet, `Ctrl+X/C/V`, `Ctrl+Z`, `Ctrl+Shift+Z`, `Ctrl+W` wire,
  `Ctrl+G` assembly, `Ctrl+A`, `Escape`, `Delete`, `R`, `C` while inserting,
  `Ctrl++/-` zoom, `Ctrl+S` save). A command palette lists all commands.
- **Selection:** click selects; Shift toggles; drag on empty canvas box-selects;
  Escape cancels the current mode, then clears selection.
- **Modes:** insert and wire modes are visible in the status bar with a hint
  ("Click to place · R rotate · C cycle port · Esc cancel").
- **Edits:** committed on Enter or focus loss; Escape reverts the field. Invalid
  input stays in the field with the backend's message; it is never silently
  replaced.
- **Units:** written with their symbols: Ω (U+03A9), · (U+00B7), ° (U+00B0),
  µ (U+00B5), mm². Names of library items keep *sq.mm*, as projects refer to
  them by name.
- **Numbers:** unit shown beside the field; arithmetic entry allowed where it
  is today; values displayed with the field's `decimal` precision; raw value
  preserved for editing.
- **Multiple selection:** shared fields editable; differing values shown as
  "multiple values" placeholder.
- **Dialogs** for bounded tasks only (settings, analysis options, renumber,
  link references, database item selection); Enter applies, Escape cancels;
  focus trapped and restored.
- **Notifications:** transient results in the status bar; errors stay visible
  until resolved; analysis progress in the status bar and bottom panel.
- **Results overlays** on the schematic are toggleable layers (node voltages,
  fault levels, loading colours, rule violations) and never edit the document.
  One overlay at a time; states have a sign as well as a colour (ADR 0067).
- **Modes** (insert, paste, move) show their mouse actions and keys in a panel
  over the drawing, one per line. A mode ends with a click, Escape or *Cancel*,
  never by releasing a mouse button.
- **AI changes** from MCP are highlighted and listed for review.

## 6. Accessibility

- Visible focus on every interactive element; logical tab order.
- Accessible names for icon-only buttons and canvas elements (element name and
  reference).
- Contrast at least WCAG AA for text and 3:1 for icons and focus indicators.
- Storybook a11y checks must pass for EngineeringUI components.

## 7. Before completing a UI change

Build the frontend, run Vitest and the affected Playwright workflows, check
keyboard operation, disabled/busy states, narrow layouts and both themes, and
record native WebView checks that still need a packaged build.
