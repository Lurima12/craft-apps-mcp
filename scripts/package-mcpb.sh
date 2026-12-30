#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-1.3.1}"
DIST_DIR="${DIST_DIR:-$REPO_DIR/dist}"
NAME="craft-apps-mcp"
OUT="$DIST_DIR/${NAME}-v${VERSION}.mcpb"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$DIST_DIR" "$STAGE/server"
cp "$REPO_DIR/bin/craft-apps-mcp" "$STAGE/server/craft-apps-mcp.py"
cp "$REPO_DIR/bin/craft-lazy-mcp.py" "$STAGE/server/craft-lazy-mcp.py"
cp "$REPO_DIR/README.md" "$STAGE/README.md"

cat > "$STAGE/manifest.json" <<JSON
{
  "manifest_version": "0.3",
  "name": "craft-apps-mcp",
  "display_name": "Craft Apps MCP",
  "version": "${VERSION}",
  "description": "Universal auto-opening MCP server for EffectCraft, FigCraft, FilmCraft, PhotoCraft, and VectorCraft.",
  "long_description": "One MCP server for all five Craft apps. Tool names are prefixed <app>__<tool> (for example vectorcraft__draw_shape). Each app opens automatically on its first tool call and is controlled live. Supports Flatpak by default, plus native deb/rpm and AppImage overrides. Requires Linux, Python 3.8+, and the Craft apps installed on the host.",
  "author": {
    "name": "Lurima12",
    "url": "https://github.com/Lurima12"
  },
  "repository": {
    "type": "git",
    "url": "https://github.com/Lurima12/craft-apps-mcp.git"
  },
  "homepage": "https://github.com/Lurima12/craft-apps-mcp",
  "documentation": "https://github.com/Lurima12/craft-apps-mcp#readme",
  "support": "https://github.com/Lurima12/craft-apps-mcp/issues",
  "keywords": ["craft", "vectorcraft", "effectcraft", "figcraft", "filmcraft", "photocraft", "mcp"],
  "server": {
    "type": "python",
    "entry_point": "server/craft-apps-mcp.py",
    "mcp_config": {
      "command": "python3",
      "args": ["\${__dirname}/server/craft-apps-mcp.py"],
      "env": {}
    }
  },
  "tools_generated": true,
  "compatibility": {
    "platforms": ["linux"],
    "runtimes": {
      "python": ">=3.8"
    }
  }
}
JSON

python3 -m json.tool "$STAGE/manifest.json" >/dev/null
(cd "$STAGE" && rm -f "$OUT" && zip -qr "$OUT" manifest.json server README.md)
(cd "$DIST_DIR" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256")
echo "packed $OUT"
