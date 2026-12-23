#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
INSTALLED=()

mkdir -p "$BIN_DIR" "$APP_DIR" "$UNIT_DIR"

if [ -f "$REPO_DIR/bin/craft-lazy-mcp.py" ]; then
  install -m 0755 "$REPO_DIR/bin/craft-lazy-mcp.py" "$BIN_DIR/craft-lazy-mcp.py"
fi

if [ -f "$REPO_DIR/bin/craft-apps-mcp" ]; then
  install -m 0755 "$REPO_DIR/bin/craft-apps-mcp" "$BIN_DIR/craft-apps-mcp"
fi

if [ -f "$REPO_DIR/bin/craft-configure-clients.py" ]; then
  install -m 0755 "$REPO_DIR/bin/craft-configure-clients.py" "$BIN_DIR/craft-configure-clients.py"
fi

for app in effectcraft figcraft filmcraft photocraft vectorcraft; do
  src="$REPO_DIR/bin/${app}-mcp"
  if [ -f "$src" ]; then
    install -m 0755 "$src" "$BIN_DIR/${app}-mcp"
    INSTALLED+=("$app")
  fi
done

if [ "${#INSTALLED[@]}" -eq 0 ]; then
  echo "Error: no MCP wrappers found in $REPO_DIR/bin" >&2
  exit 1
fi

if [ -f "$REPO_DIR/bin/ensure-filmcraft-desktop.py" ]; then
  install -m 0755 "$REPO_DIR/bin/ensure-filmcraft-desktop.py" "$BIN_DIR/"
fi

if [ -f "$REPO_DIR/desktop/ai.storyteller.filmcraft.desktop" ]; then
  install -m 0644 "$REPO_DIR/desktop/ai.storyteller.filmcraft.desktop" "$APP_DIR/ai.storyteller.filmcraft.desktop"
fi

if [ -f "$REPO_DIR/systemd/filmcraft-desktop-guard.service" ]; then
  install -m 0644 \
    "$REPO_DIR/systemd/filmcraft-desktop-guard.service" \
    "$REPO_DIR/systemd/filmcraft-desktop-guard.timer" \
    "$REPO_DIR/systemd/filmcraft-desktop-guard.path" \
    "$UNIT_DIR/"
fi

# VectorCraft / PhotoCraft setup: let the open window publish its agent connection.
if [ -f "$REPO_DIR/bin/vectorcraft-mcp" ]; then
  python3 - "$HOME" <<'PY'
import json, os, sys
home = sys.argv[1]
p = os.path.join(home, ".var/app/ai.storyteller.vectorcraft/config/vectorcraft/agents.json")
os.makedirs(os.path.dirname(p), exist_ok=True)
data = {}
if os.path.exists(p):
    try: data = json.load(open(p))
    except Exception: data = {}
data.update({"connectAgents": True, "allowAgentControl": True, "controlPort": 0, "whenAppClosed": "launch"})
with open(p, "w") as f: json.dump(data, f, indent=2); f.write("\n")
os.chmod(p, 0o600)
PY
fi

if [ -f "$REPO_DIR/bin/photocraft-mcp" ]; then
  python3 - "$HOME" <<'PY'
import os, re, sys
home = sys.argv[1]
p = os.path.join(home, ".var/app/ai.storyteller.photocraft/config/photocraft/config.toml")
os.makedirs(os.path.dirname(p), exist_ok=True)
if not os.path.exists(p):
    open(p, "w").write('[integrations]\nallowAgentControl = true\nconnectAgents = true\ncontrolPort = 0\nwhenAppClosed = "launch"\n')
else:
    s = open(p).read()
    if "[integrations]" in s:
        block = re.search(r'(?ms)^\[integrations\]\n(.*?)(?=^\[|\Z)', s)
        body = block.group(1) if block else ""
        need = []
        for key, val in [("allowAgentControl", "true"), ("connectAgents", "true"), ("controlPort", "0"), ("whenAppClosed", "\"launch\"")]:
            if re.search(rf'(?m)^{key}\s*=', body):
                body = re.sub(rf'(?m)^{key}\s*=.*$', f'{key} = {val}', body)
            else:
                need.append(f'{key} = {val}')
        body = body.rstrip()
        if need:
            body += "\n" + "\n".join(need)
        body += "\n"
        s = s[:block.start()] + "[integrations]\n" + body + s[block.end():]
    else:
        s = s.rstrip() + '\n\n[integrations]\nallowAgentControl = true\nconnectAgents = true\ncontrolPort = 0\nwhenAppClosed = "launch"\n'
    open(p, "w").write(s)
PY
fi

# FilmCraft setup: generate local control token (never committed) and pass via Flatpak override.
if [ -f "$REPO_DIR/bin/filmcraft-mcp" ]; then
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

  if [ -f "$UNIT_DIR/filmcraft-desktop-guard.service" ]; then
    systemctl --user daemon-reload
    systemctl --user enable --now filmcraft-desktop-guard.timer filmcraft-desktop-guard.path
    systemctl --user start filmcraft-desktop-guard.service
  fi
fi

echo
echo "Installed: ${INSTALLED[*]}"
echo
echo "MCP entries for ~/.config/opencode/opencode.json:"
python3 - "$HOME" "${INSTALLED[@]}" <<'PY'
import json, sys
home = sys.argv[1]
apps = sys.argv[2:]
cfg = {
    "mcp": {
        app: {
            "type": "local",
            "command": [f"{home}/.local/bin/{app}-mcp"],
            "enabled": True,
            **({"protocol": "legacy"} if app == "filmcraft" else {}),
        }
        for app in apps
    }
}
print(json.dumps(cfg, indent=2))
PY
echo
echo "Merge only the mcp entries into your existing config. Restart OpenCode fully once."
