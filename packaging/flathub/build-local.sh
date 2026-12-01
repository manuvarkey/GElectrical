#!/bin/sh
# Test the Flathub manifest with the working tree instead of the release tag
# and with the sidecar built by `pixi run -e bundle bundle-backend`
# (modern/src-tauri/resources/backend) instead of the release archive.
# --manifest-only writes local.json without building (used by CI).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
python3 - <<'PY'
import json
manifest = json.load(open("com.kavilgroup.gelectrical.json"))
backend, app = manifest["modules"]
backend["sources"][0] = {"type": "dir", "path": "../../modern/src-tauri/resources/backend"}
app["sources"][0] = {
    "type": "dir",
    "path": "../..",
    "skip": [".git", ".pixi", "pvenv", "node_modules", "modern/node_modules",
             "packages/engineering-ui/node_modules", "modern/dist", "packages/engineering-ui/dist",
             "packages/engineering-ui/storybook-static", "modern/src-tauri/target",
             "modern/src-tauri/resources", "modern/test-results", "build", "build-dir", "repo",
             "app", "reference", "screenshots", "mockups", "source", "docs", "tests",
             "gelectrical.flatpak", ".flatpak-builder",
             "packaging/flathub/build-dir", "packaging/flathub/repo",
             "packaging/flathub/.flatpak-builder", "packaging/flathub/local.json",
             "packaging/flathub/gelectrical.flatpak"],
}
json.dump(manifest, open("local.json", "w"), indent=4)
PY
[ "${1:-}" = "--manifest-only" ] && exit 0
flatpak-builder --user --install-deps-from=flathub --force-clean \
  --repo=repo build-dir local.json
flatpak build-bundle repo gelectrical.flatpak com.kavilgroup.gelectrical
echo "$here/gelectrical.flatpak"
