# 0054. Desktop window styles

- Status: Proposed (2026-12-18, for evaluation; owner to accept or reject)
- Date: 2026-12-18
- Related: [EngineeringUI](../architecture/engineering-ui.md) section 4,
  [UI guidelines](../ui-guidelines.md) section 3

## Context

The window has one look, the EngineeringUI style (warm amber accent), in
light and dark. Next to native applications it stands out: the title bar,
window buttons, hover states and accent differ from those of GNOME, KDE
Plasma and Windows 11. The goal is that GElectrical fits in with the
desktop it runs on.

Options considered:

1. **Use a desktop CSS framework** (AdwaveCSS or similar Adwaita CSS ports,
   Fluent UI Web Components, Fluent UI React). Rejected. These style their own
   markup and components, while the UI is Quasar plus EngineeringUI; two
   stylesheets would compete for the same elements. Fluent UI's main
   library is React-only, the web components would be a second component
   set, and each library's licence and size would have to be cleared for the
   MIT EngineeringUI package.
2. **Token sets per desktop** (chosen). EngineeringUI already draws every
   colour, radius and shadow from semantic tokens (`theme/tokens.css`), so a
   desktop look is a set of token values, plus a few new tokens for what
   was still fixed (hover style, field outline, header bar).

## Decision

1. **Window style as a second theme axis.** `useTheme()` gains a style next
   to light/dark/system: `default`, `adwaita` (GNOME), `breeze` (KDE
   Plasma) or `fluent` (Windows 11), set as `data-theme-style` on the root
   element. Styles are defined in `theme/desktop-styles.css`, one light and
   one dark block each. The colours are our own values that resemble each
   desktop's look; no code or artwork of those projects is used.
2. **"Match the desktop" is the application default.** The style preference
   `desktop` resolves to the desktop's style. The Tauri shell reports it
   (`desktop_style` command: Fluent on Windows, Breeze when
   `XDG_CURRENT_DESKTOP` names KDE, Adwaita on other Linux desktops, the
   default style elsewhere). In a browser EngineeringUI guesses from the
   platform string. EngineeringUI's own default stays `default`.
3. **What a style changes:** surfaces, text and border colours, accent and
   selection, focus ring, radii, shadows, hover and pressed states of tool
   buttons and menu rows (new `--eui-hover-*`, `--eui-pressed-*`,
   `--eui-menu-hover-*`, `--eui-tool-radius` tokens), field outlines
   (`--eui-field-border`, `--eui-field-border-bottom`), header bar background
   and title position, and the shape of the window buttons (app
   `WindowControls`; on Windows the caption buttons fill the title bar's
   height and end at the window edge). The default style keeps its amber
   tint and outline for hover and pressed, now with rounded corners like
   KDE's tool buttons (`--eui-tool-radius` follows `--eui-radius`); the
   outer buttons of a joined header group round to the group's frame.
4. **What a style leaves alone:**
   - Compact density (control and row heights). The desktops' 34-40 px
     controls would cost too much room in an engineering tool.
   - Fonts. `system-ui` already gives the desktop's interface font, and the
     font settings override it.
   - Schematic, chart, document-tile and state (success, warning, danger,
     info) colours. They carry engineering meaning and must not change with
     the look. Only the drawing background follows the style. The selected
     element on the drawing stays amber in every style.
   - Read-only fields keep their dashed outline in every style, including
     Adwaita, where editable fields have no outline, because engineers rely
     on it to tell inputs from results.
5. **Contrast.** Accent text and fill colours are chosen for WCAG AA (4.5:1)
   where text is drawn on them. Some are therefore a shade darker than the
   desktop's own accent (for example Adwaita's fill is `#1c71d8`, not
   `#3584e4`). Breeze's light blue fill and Fluent's dark-mode blue take dark
   text. Focus rings aim for 3:1.
6. **Saved setting.** The program setting `Interface.theme_style` (a new
   field code, default `desktop`) stores the choice. Old settings files load
   with the default. The settings dialog shows it as a list under the theme
   cards (the cards picture the chosen style); it applies with Apply.
7. **No first frame in another style.** At start-up the desktop style from
   the shell is awaited together with the program settings, and both are
   applied before the window is shown. In a browser the page stays hidden
   (`html:not([data-shown])` in `index.html`) until the same point.

## Consequences

- No new dependency; the styles are plain CSS tokens in the MIT package.
- Components must use the interaction tokens instead of
  `--eui-accent-soft` plus an `--eui-accent` outline for hover and pressed
  states, or they will keep the amber look in desktop styles.
- Every style must be checked in light and dark (Storybook toolbar "Style",
  stories Theme/Tokens).
- Not covered yet: the Windows accent colour (needs a shell command reading
  the system accent), the Mica window backdrop, macOS, and saving the
  "follow the system" theme choice (only `dark_mode` true or false is
  saved today).

## Evaluation status

Implemented for evaluation. Checked: `npm run typecheck`, Prettier, and the
app loading on the real backend (`npm run dev`) in all four styles, light
and dark, with the settings dialog. Not yet run: the full `npm run check`,
Storybook, end-to-end tests, `cargo check`, Python tests, and a visual
review in the desktop app on GNOME, KDE Plasma and Windows 11 (the window
buttons only show in the desktop app).
