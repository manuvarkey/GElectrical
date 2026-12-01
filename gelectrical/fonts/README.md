# Bundled fonts

Registered for the process at start-up by `gelectrical/core/fonts.py`
(fontconfig, Windows GDI; the legacy GTK graph view adds Matplotlib) and referenced with `@font-face` in
reports and in the desktop frontend. Owner decision A11 (2026-11-30).

| File | Font | Version / source | Licence |
| --- | --- | --- | --- |
| `osifont.ttf` | osifont (ISO 3098 lettering), drawing default | <https://github.com/hikikomori82/osifont> at `2e9aa86a8a09b044e08c00f5a4a2505dc3ca9f6e`, file `osifont.ttf`, unmodified | GNU GPL version 3 with the GPL font exception (`LICENSE-osifont-GPL-3.0.txt`; exception text in the font's name table) |
| `Iosevka-Regular.ttf`, `Iosevka-Bold.ttf` | Iosevka, report default | Iosevka 32.5.0 (<https://github.com/be5invis/Iosevka>), face "Iosevka" of `Iosevka-Regular.ttc` / `Iosevka-Bold.ttc` (PkgTTC), subset with fontTools to U+0020–024F, Greek, general punctuation, super/subscripts, currency, letterlike, number forms, arrows, mathematical operators, miscellaneous technical, enclosed alphanumerics, box drawing and geometric shapes | SIL Open Font License 1.1 (`LICENSE-Iosevka.md`); no Reserved Font Name |

The osifont font exception: documents (PDF drawings and reports) that embed
the font are not covered by the GPL because of the font.
