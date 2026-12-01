# Legacy GTK packaging

The Snap configuration of the legacy GTK application (`snapcraft.yaml`,
`snap/gui/`), moved here in M14 so that the repository root holds the Snap of
the Tauri application ([ADR 0027](../../docs/decisions/0027-distribution.md)).
It is kept for reference and no longer builds from this folder: its sources
are relative to the repository root. The other legacy packaging files
(`com.kavilgroup.gelectrical.json`, `build_flatpak.sh`, `installer.nsi`,
`pyinstaller_spec.spec`, `setup.py`, `app/`) stay at the root until the legacy
UI is retired (M15).
