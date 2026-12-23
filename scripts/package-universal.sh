#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-1.3.0}"
DIST_DIR="${DIST_DIR:-$REPO_DIR/dist}"
NAME="craft-apps-mcp-universal-v${VERSION}"
STAGE_ROOT="$(mktemp -d)"
trap 'rm -rf "$STAGE_ROOT"' EXIT

mkdir -p "$DIST_DIR" "$STAGE_ROOT/$NAME"

# Copy tracked/needed repo files, excluding git/dist/pycache
tar -C "$REPO_DIR" \
  --exclude='./.git' --exclude='./dist' --exclude='__pycache__' --exclude='*.pyc' \
  -cf - . | tar -C "$STAGE_ROOT/$NAME" -xf -

(cd "$STAGE_ROOT" && tar -czf "$DIST_DIR/${NAME}.tar.gz" "$NAME")
if command -v zip >/dev/null 2>&1; then
  (cd "$STAGE_ROOT" && zip -qr "$DIST_DIR/${NAME}.zip" "$NAME")
fi
(cd "$DIST_DIR" && sha256sum "${NAME}.tar.gz" > "${NAME}.tar.gz.sha256")
if [ -f "$DIST_DIR/${NAME}.zip" ]; then
  (cd "$DIST_DIR" && sha256sum "${NAME}.zip" > "${NAME}.zip.sha256")
fi
echo "packed $DIST_DIR/${NAME}.tar.gz"
