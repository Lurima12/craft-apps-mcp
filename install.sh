#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

mkdir -p "$BIN_DIR" "$APP_DIR" "$UNIT_DIR"

install -m 0755 \
  "$REPO_DIR/bin/effectcraft-mcp" \
  "$REPO_DIR/bin/figcraft-mcp" \
  "$REPO_DIR/bin/filmcraft-mcp" \
  "$REPO_DIR/bin/photocraft-mcp" \
  "$REPO_DIR/bin/vectorcraft-mcp" \
  "$REPO_DIR/bin/filmcraft-lazy-mcp.py" \
  "$REPO_DIR/bin/ensure-filmcraft-desktop.py" \
  "$BIN_DIR/"

install -m 0644 "$REPO_DIR/desktop/ai.storyteller.filmcraft.desktop" "$APP_DIR/ai.storyteller.filmcraft.desktop"

install -m 0644 \
  "$REPO_DIR/systemd/filmcraft-desktop-guard.service" \
  "$REPO_DIR/systemd/filmcraft-desktop-guard.timer" \
  "$REPO_DIR/systemd/filmcraft-desktop-guard.path" \
  "$UNIT_DIR/"

# Generate FilmCraft's local control token if missing. Never commit it.
TOKEN_FILE="${FILMCRAFT_CONTROL_TOKEN_FILE:-$HOME/.config/filmcraft/control-token}"
mkdir -p "$(dirname "$TOKEN_FILE")"
if [ ! -s "$TOKEN_FILE" ]; then
  ( umask 077; head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$TOKEN_FILE" )
fi
TOKEN="$(tr -d '[:space:]' < "$TOKEN_FILE")"
if ! [[ "$TOKEN" =~ ^[0-9a-fA-F]{64}$ ]]; then
  echo "Error: FilmCraft token must be 64 hex characters: $TOKEN_FILE" >&2
  exit 1
fi

flatpak override --user --env="FILMCRAFT_CONTROL_TOKEN=$TOKEN" ai.storyteller.filmcraft

systemctl --user daemon-reload
systemctl --user enable --now filmcraft-desktop-guard.timer filmcraft-desktop-guard.path
systemctl --user start filmcraft-desktop-guard.service

echo
echo "Installed. MCP entries for ~/.config/opencode/opencode.json:"
python3 - "$HOME" <<'PY'
import json, sys
home = sys.argv[1]
cfg = {
    "mcp": {
        name: {
            "type": "local",
            "command": [f"{home}/.local/bin/{name}-mcp"],
            "enabled": True,
            **({"protocol": "legacy"} if name == "filmcraft" else {}),
        }
        for name in ["effectcraft", "figcraft", "filmcraft", "photocraft", "vectorcraft"]
    }
}
print(json.dumps(cfg, indent=2))
PY
echo
echo "Merge only the mcp entries into your existing config. Restart OpenCode fully once."
