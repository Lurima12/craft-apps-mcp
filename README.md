# Craft Apps MCP

Lazy auto-open MCP wrappers for the ArtCraft suite apps. Works with OpenCode and other MCP clients (Claude Desktop, Claude Code, Cursor, Gemini CLI, Codex CLI, Windsurf, and more via the generic stdio config).

Universal single-server form: `craft-apps-mcp` exposes all apps under one MCP entry with tool names like `vectorcraft__draw_shape`, `effectcraft__ui_inspect`, `filmcraft__doc_inspect`.

> Note: local stdio MCP works with clients that can launch local processes. Web-only ChatGPT does not run local stdio servers; use a client/gateway that can run local stdio MCP (or a remote MCP tunnel) for ChatGPT web.

The MCP servers stay connected from OpenCode startup even when the GUI apps are closed. On a tool call, the proxy opens the app on the host (Flatpak/native/AppImage) and forwards the call to the live window in real time so the work is visible in the app. Closing or reopening the app later is handled on the next call without restarting OpenCode.

## Covered apps

| App | Wrapper | Behavior |
| --- | --- | --- |
| EffectCraft | `effectcraft-mcp` | Auto-opens with `--control`, then live bridge with token |
| FigCraft | `figcraft-mcp` | Auto-opens with `--control`, then live attach with token |
| PhotoCraft | `photocraft-mcp` | Auto-opens with AI agents enabled, live connection file |
| VectorCraft | `vectorcraft-mcp` | Auto-opens with AI agents enabled, live connection file |
| FilmCraft | `filmcraft-mcp` | Auto-opens with `--control`, then live bridge with token |

## Backends

Each wrapper auto-detects its backend:

1. **Flatpak** (default) — uses `flatpak run --command=<app>-cli <app-id> mcp`.
2. **Native `.deb` / `.rpm`** — uses `<app>-cli` from `PATH` if Flatpak is not installed.
3. **AppImage** — set `CRAFT_<APP>_APPIMAGE` to the AppImage path (or a CLI-capable wrapper), or set `CRAFT_<APP>_CLI` to any executable CLI.

Examples:

```bash
# Force Flatpak
CRAFT_BACKEND=flatpak effectcraft-mcp

# Native deb/rpm CLI from PATH
CRAFT_BACKEND=native effectcraft-mcp

# Explicit CLI or AppImage path
CRAFT_EFFECTCRAFT_CLI=/path/to/effectcraft-cli effectcraft-mcp
CRAFT_EFFECTCRAFT_APPIMAGE=/path/to/EffectCraft.AppImage effectcraft-mcp
```

`<APP>` is uppercase: `EFFECTCRAFT`, `FIGCRAFT`, `FILMCRAFT`, `PHOTOCRAFT`, `VECTORCRAFT`.

If an AppImage only exposes the GUI, extract/provide its CLI binary and point `CRAFT_<APP>_CLI` at it.

## Files

- `bin/*-mcp` — per-app MCP command wrappers.
- `bin/craft-lazy-mcp.py` — persistent auto-open MCP proxy shared by all apps.
- `bin/craft-apps-mcp` — universal single-server aggregator exposing all apps as `<app>__<tool>`.
- `bin/craft-configure-clients.py` — configures Claude Desktop, Cursor, Gemini CLI, Codex CLI, Windsurf, Claude Code (if present), and writes a generic config.
- `install-universal.sh` — installs everything and configures common MCP clients.
- `scripts/package-mcpb.sh` — builds the `.mcpb` bundle.
- `bin/ensure-filmcraft-desktop.py` — restores FilmCraft's desktop `Exec` if an update resets it.
- `desktop/ai.storyteller.filmcraft.desktop` — FilmCraft launcher template with `--control 0`.
- `systemd/filmcraft-desktop-guard.*` — user timer/path units that run the desktop guard.
- `examples/opencode.mcp.example.json` — MCP entries to merge into `~/.config/opencode/opencode.json`.
- `install.sh` — installs files and enables the guard.

## Requirements

- **OS:** Linux desktop (Wayland or X11)
- **Python:** Python 3.8+ with standard library only
- **MCP client:** any client supporting local stdio MCP servers (OpenCode, Claude Desktop, Claude Code, Cursor, Gemini CLI, Codex CLI, Windsurf, etc.)
- **Craft apps installed:** EffectCraft, FigCraft, FilmCraft, PhotoCraft, VectorCraft
- **App backend:** one of:
  - Flatpak apps (`flatpak run ...`) — default
  - Native `.deb`/`.rpm` installs providing `<app>-cli` in `PATH`
  - AppImage via `CRAFT_<APP>_APPIMAGE` or `CRAFT_<APP>_CLI`
- **Flatpak command:** `flatpak` available on `PATH` for the default backend
- **Shell:** `bash` and `python3`
- **systemd user session:** needed for the FilmCraft desktop guard (`filmcraft-desktop-guard.timer`/`.path`); FilmCraft MCP itself still works without it when launched from MCP
- **Git:** optional, only for `git clone` install method
- **Disk:** no extra runtime dependencies; no model/API keys required

## Install

### Option 1: Git clone

```bash
git clone https://github.com/Lurima12/craft-apps-mcp.git
cd craft-apps-mcp
./install.sh
```

Update later with:

```bash
git pull
./install.sh
```

### Option 2: Universal installer (any MCP client)

```bash
git clone https://github.com/Lurima12/craft-apps-mcp.git
cd craft-apps-mcp
./install-universal.sh
```

This installs the universal `craft-apps-mcp` server (all apps in one MCP entry) and configures detected clients: Claude Desktop, Claude Code (if `~/.claude.json` exists), Cursor, Gemini CLI, Codex CLI, Windsurf. It also writes a generic config snippet to `~/.config/craft-apps-mcp/client-config.json` for any other stdio MCP client.

Manual generic stdio config for any client:

```json
{
  "mcpServers": {
    "craft-apps-mcp": {
      "command": "/home/YOUR_USER/.local/bin/craft-apps-mcp"
    }
  }
}
```

Universal release archive: `craft-apps-mcp-universal-v1.3.0.tar.gz` (or `.zip`) on the Releases page.

### Option 3: MCP Bundle (`.mcpb`)

Download `craft-apps-mcp-v1.3.1.mcpb` from the [Releases page](https://github.com/Lurima12/craft-apps-mcp/releases) and open it in Claude Desktop (or any MCPB-compatible client). Requires Python 3.8+ and the Craft apps installed. The bundle includes the universal server and lazy proxy; no `install.sh` needed.

### Option 4: Per-app release package

Download the individual app archive from the [Releases page](https://github.com/Lurima12/craft-apps-mcp/releases), extract it, then run:

```bash
tar -xzf <app>-mcp-v1.2.0.tar.gz
cd <app>-mcp-v1.2.0
./install.sh
```

Then merge the printed MCP entries into `~/.config/opencode/opencode.json` (or copy from `examples/opencode.mcp.example.json` and replace `/home/YOUR_USER`).

Restart OpenCode fully once so the MCP connections reload.

## Tested with

- **OpenCode 2.6.6** on Linux (systemd user session)
- EffectCraft 0.27.0
- FigCraft 0.21.0
- FilmCraft 0.21.1
- PhotoCraft 0.24.6
- VectorCraft 0.27.0

The Flatpak backend was tested end-to-end with OpenCode: all five MCP servers connected and listed tools. Native `.deb`/`.rpm` and AppImage dispatch paths were tested with stub executables only, not real distro packages or AppImages.

## Notes

- `install.sh` enables live agent connection settings for VectorCraft (`agents.json`) and PhotoCraft (`config.toml` `[integrations]`), in addition to FilmCraft's control token/guard.
- Auto-open and live control were tested end-to-end on all five apps: VectorCraft, EffectCraft, FigCraft, PhotoCraft, and FilmCraft.
- FilmCraft 0.21 needs `--control` for live-window automation. Its desktop entry is kept in control mode by the systemd guard.
- The FilmCraft token is generated locally at `~/.config/filmcraft/control-token` (mode 600) and passed through `flatpak override --user --env=...`, never stored in this repo.
- Other apps use their original desktop launch entries; no desktop override is needed for them.
- FilmCraft uses `"protocol": "legacy"` in OpenCode because its 0.21 CLI does not speak the 2026-07-28 MCP result fields.
