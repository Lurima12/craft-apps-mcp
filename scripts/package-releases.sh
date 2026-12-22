#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-1.1.0}"
DIST_DIR="${DIST_DIR:-$REPO_DIR/dist}"
STAGE_ROOT="$(mktemp -d)"
trap 'rm -rf "$STAGE_ROOT"' EXIT

mkdir -p "$DIST_DIR"

pack_app() {
  local app="$1"
  local stage="$STAGE_ROOT/${app}-mcp-v${VERSION}"
  mkdir -p "$stage/bin"

  cp "$REPO_DIR/install.sh" "$REPO_DIR/README.md" "$stage/"
  cp "$REPO_DIR/bin/craft-mcp-common.sh" "$stage/bin/"
  cp "$REPO_DIR/bin/${app}-mcp" "$stage/bin/"

  if [ "$app" = "filmcraft" ]; then
    mkdir -p "$stage/desktop" "$stage/systemd"
    cp "$REPO_DIR/bin/filmcraft-lazy-mcp.py" "$REPO_DIR/bin/ensure-filmcraft-desktop.py" "$stage/bin/"
    cp "$REPO_DIR/desktop/ai.storyteller.filmcraft.desktop" "$stage/desktop/"
    cp "$REPO_DIR/systemd/filmcraft-desktop-guard.service" \
       "$REPO_DIR/systemd/filmcraft-desktop-guard.timer" \
       "$REPO_DIR/systemd/filmcraft-desktop-guard.path" \
       "$stage/systemd/"
  fi

  local archive="$DIST_DIR/${app}-mcp-v${VERSION}.tar.gz"
  tar -C "$STAGE_ROOT" -czf "$archive" "${app}-mcp-v${VERSION}"
  (cd "$DIST_DIR" && sha256sum "$(basename "$archive")" > "$(basename "$archive").sha256")
  echo "packed $archive"
}

for app in effectcraft figcraft filmcraft photocraft vectorcraft; do
  pack_app "$app"
done
