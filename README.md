# Craft Apps MCP

Lazy auto-open MCP wrappers for the ArtCraft suite apps in OpenCode.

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

- `bin/*-mcp` — OpenCode MCP command wrappers.
- `bin/craft-lazy-mcp.py` — persistent auto-open MCP proxy shared by all apps.
- `bin/ensure-filmcraft-desktop.py` — restores FilmCraft's desktop `Exec` if an update resets it.
- `desktop/ai.storyteller.filmcraft.desktop` — FilmCraft launcher template with `--control 0`.
- `systemd/filmcraft-desktop-guard.*` — user timer/path units that run the desktop guard.
- `examples/opencode.mcp.example.json` — MCP entries to merge into `~/.config/opencode/opencode.json`.
- `install.sh` — installs files and enables the guard.

## Install

Requirements: ArtCraft apps (Flatpak, native `.deb`/`.rpm`, or AppImage), OpenCode, Python 3, systemd user session.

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

### Option 2: Release package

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
