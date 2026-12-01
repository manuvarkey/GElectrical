# Installation

This page describes GElectrical 2.0 and later. The drawing font (osifont)
and the report font (Iosevka) ship with the application, so no font needs to
be installed.

## Binary

Packages of each release are attached to the
[latest release](https://github.com/manuvarkey/GElectrical/releases/latest).
Every package registers `.gepro` project files, so a project opens with
GElectrical from the file manager.

### Windows

Download `GElectrical_<version>_x64-setup.exe` and run it. It installs for
the current user, or for all users when started as administrator. Windows
10 and 11 include the WebView2 runtime the application needs; the installer
downloads it on older systems.

The installer is not code-signed. Windows SmartScreen may warn that the
publisher is unknown; choose **More info**, then **Run anyway**.

### Linux

- **Flathub:** install [GElectrical](https://flathub.org/apps/com.kavilgroup.gelectrical)
  from your software centre, or run
  `flatpak install flathub com.kavilgroup.gelectrical`. See
  [flatpak.org/setup](https://flatpak.org/setup/) to set up Flathub. The
  Flatpak reaches your files through the system file chooser.
- **Snap Store:** `sudo snap install gelectrical`.
- **Debian and Ubuntu (22.04 or later):** download `GElectrical_<version>_amd64.deb`
  and install it with `sudo apt install ./GElectrical_<version>_amd64.deb`.
- **Other distributions:** download `GElectrical_<version>_amd64.AppImage`,
  make it executable (`chmod +x`) and run it. AppImages need FUSE 2
  (`libfuse2`); without it, run the file with `--appimage-extract-and-run`.

### macOS

Builds for macOS are experimental and not code-signed. After moving
GElectrical to Applications, open it once with **right-click → Open** to
pass the Gatekeeper warning.

## Source

The development environment is managed with [pixi](https://pixi.sh) and
Node.js; see the
[development guidelines](https://github.com/manuvarkey/GElectrical/blob/master/docs/development-guidelines.md)
in the repository. In short:

```bash
git clone https://github.com/manuvarkey/GElectrical.git
cd GElectrical
pixi install
npm ci
npm run tauri:dev     # the desktop application against the pixi backend
```

The legacy GTK interface of version 1.x still runs from the same checkout
with `pixi run -e legacy start` until it is retired (the `legacy`
environment adds Matplotlib for its graph view).
