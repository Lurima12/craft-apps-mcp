#!/usr/bin/env python3
"""Configure common MCP clients to use the universal Craft Apps MCP server.

Safe: creates backups before changing existing config files and preserves
existing entries. Clients that use a different format can copy the printed
JSON snippet.
"""
import json
import os
import re
import shutil
import sys

HOME = os.path.expanduser("~")
COMMAND = os.environ.get("CRAFT_APPS_MCP_COMMAND", os.path.join(HOME, ".local/bin/craft-apps-mcp"))
SERVER_NAME = "craft-apps-mcp"


def backup(path):
    if os.path.exists(path):
        bak = path + ".bak-craft-apps-mcp"
        if not os.path.exists(bak):
            shutil.copy2(path, bak)


def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        backup(path)
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    backup(path)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def configure_json_mcp_servers(path, label, force=True):
    """Claude Desktop / Cursor / Gemini CLI / Windsurf style JSON with mcpServers."""
    if not force and not os.path.exists(path):
        return False
    data = load_json(path, {})
    if not isinstance(data, dict):
        data = {}
    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
    servers[SERVER_NAME] = {"command": COMMAND}
    data["mcpServers"] = servers
    write_json(path, data)
    print(f"configured {label}: {path}")
    return True


def configure_opencode(path):
    if not os.path.exists(path):
        return False
    data = load_json(path, {})
    if not isinstance(data, dict):
        return False
    mcp = data.get("mcp")
    if not isinstance(mcp, dict):
        mcp = {}
    # If per-app entries already exist, keep them; otherwise add aggregate.
    old = {"effectcraft", "figcraft", "filmcraft", "photocraft", "vectorcraft"}
    if old & set(mcp.keys()):
        print(f"skip OpenCode edit (per-app entries already configured): {path}")
        return False
    mcp[SERVER_NAME] = {
        "type": "local",
        "command": [COMMAND],
        "enabled": True,
        "protocol": "legacy",
    }
    data["mcp"] = mcp
    write_json(path, data)
    print(f"configured OpenCode: {path}")
    return True


def configure_codex(path):
    # Codex uses TOML: [mcp_servers.craft-apps-mcp] command = "..." args = []
    os.makedirs(os.path.dirname(path), exist_ok=True)
    existing = ""
    if os.path.exists(path):
        backup(path)
        existing = open(path).read()
    # Remove previous section we own
    pattern = re.compile(r'(?ms)^\[mcp_servers\.craft-apps-mcp\]\n.*?(?=^\[|\Z)')
    existing = pattern.sub("", existing).rstrip()
    block = (
        f'[mcp_servers.{SERVER_NAME}]\n'
        f'command = {json.dumps(COMMAND)}\n'
        f'args = []\n'
    )
    out = (existing + "\n\n" if existing else "") + block
    with open(path, "w") as f:
        f.write(out)
    print(f"configured Codex CLI: {path}")


def configure_claude_code(path):
    if not os.path.exists(path):
        return False
    data = load_json(path, {})
    if not isinstance(data, dict):
        return False
    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
    servers[SERVER_NAME] = {"type": "stdio", "command": COMMAND, "args": []}
    data["mcpServers"] = servers
    write_json(path, data)
    print(f"configured Claude Code: {path}")
    return True


def main():
    # Always update/create the common JSON clients.
    configure_json_mcp_servers(os.path.join(HOME, ".config/Claude/claude_desktop_config.json"), "Claude Desktop")
    configure_json_mcp_servers(os.path.join(HOME, ".cursor/mcp.json"), "Cursor")
    configure_json_mcp_servers(os.path.join(HOME, ".gemini/settings.json"), "Gemini CLI")
    configure_json_mcp_servers(os.path.join(HOME, ".codeium/windsurf/mcp_config.json"), "Windsurf")

    # Claude Code global config (if present)
    if not configure_claude_code(os.path.join(HOME, ".claude.json")):
        print("Claude Code: add with `claude mcp add --transport stdio craft-apps-mcp -- " + COMMAND + "`")

    # Codex CLI
    configure_codex(os.path.join(HOME, ".codex/config.toml"))

    # OpenCode (only if it has no per-app entries already)
    configure_opencode(os.path.join(HOME, ".config/opencode/opencode.json"))

    # Generic snippet for any other MCP client
    snippet = {"mcpServers": {SERVER_NAME: {"command": COMMAND}}}
    out = os.path.join(HOME, ".config/craft-apps-mcp/client-config.json")
    write_json(out, snippet)
    print("\nGeneric stdio MCP config (copy to any other client):")
    print(json.dumps(snippet, indent=2))
    print(f"\nSaved: {out}")
    print("Restart your AI clients so they reload MCP entries.")


if __name__ == "__main__":
    main()
