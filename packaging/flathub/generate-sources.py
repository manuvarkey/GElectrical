#!/usr/bin/env python3
"""Generate the offline Flatpak sources for building the GElectrical shell.

Flathub builds without network access, so every Rust crate and npm package is
listed with its URL and checksum. Run this after changing
modern/src-tauri/Cargo.lock or package-lock.json:

    python3 packaging/flathub/generate-sources.py

It writes cargo-sources.json and node-sources.json next to this script. The
Python backend is not built here: the manifest installs the PyInstaller
sidecar archive of the release (ADR 0027).

Adapted from GEstimator packaging/flathub/generate-sources.py at f4b5da71
"""

import base64
import json
import re
from pathlib import Path

import tomllib

here = Path(__file__).resolve().parent
root = here.parents[1]


def write(name, sources):
    (here / name).write_text(json.dumps(sources, indent=4) + "\n", encoding="utf-8")
    print(f"{name}: {len(sources)} sources")


def cargo_sources():
    """crates.io packages from Cargo.lock, vendored for `cargo --offline`."""
    lock = tomllib.loads((root / "modern/src-tauri/Cargo.lock").read_text(encoding="utf-8"))
    sources = []
    for package in lock["package"]:
        source = package.get("source", "")
        if not source:
            continue  # The application crate itself.
        if source != "registry+https://github.com/rust-lang/crates.io-index":
            raise SystemExit(f"Unsupported Cargo source for {package['name']}: {source}")
        name, version, checksum = package["name"], package["version"], package["checksum"]
        dest = f"cargo/vendor/{name}-{version}"
        sources.append(
            {
                "type": "archive",
                "archive-type": "tar-gzip",
                "url": f"https://static.crates.io/crates/{name}/{name}-{version}.crate",
                "sha256": checksum,
                "dest": dest,
            }
        )
        sources.append(
            {
                "type": "inline",
                "contents": json.dumps({"package": checksum, "files": {}}),
                "dest": dest,
                "dest-filename": ".cargo-checksum.json",
            }
        )
    sources.append(
        {
            "type": "inline",
            "contents": '[source.vendored-sources]\ndirectory = "cargo/vendor"\n\n'
            '[source.crates-io]\nreplace-with = "vendored-sources"\n',
            "dest": "cargo",
            "dest-filename": "config.toml",
        }
    )
    return sources


def node_sources():
    """npm tarballs from the workspace package-lock.json, added to an npm
    cache for `npm ci --offline` (workspace packages have no tarball)."""
    lock = json.loads((root / "package-lock.json").read_text(encoding="utf-8"))
    sources = []
    seen = set()
    for path, package in lock["packages"].items():
        if not path or package.get("link") or "resolved" not in package:
            continue
        url, integrity = package["resolved"], package["integrity"]
        if url in seen:
            continue
        seen.add(url)
        algorithm, digest = integrity.split("-", 1)
        if algorithm not in ("sha512", "sha256", "sha1"):
            raise SystemExit(f"Unsupported integrity for {path}: {algorithm}")
        sources.append(
            {
                "type": "file",
                "url": url,
                algorithm: base64.b64decode(digest).hex(),
                "dest": "npm-tarballs",
                "dest-filename": re.sub(
                    r"[^A-Za-z0-9._-]", "_", url.rsplit("/-/", 1)[0].split("registry.npmjs.org/", 1)[-1]
                )
                + "-"
                + url.rsplit("/", 1)[-1],
            }
        )
    return sources


if __name__ == "__main__":
    write("cargo-sources.json", cargo_sources())
    write("node-sources.json", node_sources())
