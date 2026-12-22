# Craft Apps MCP

Lazy MCP wrappers for the ArtCraft suite apps in OpenCode.

The MCP servers stay connected from OpenCode startup even when the GUI apps are closed. When an app is opened later, the next tool call can use the live window. If the app is closed, supported CLIs fall back to a headless session.

## Covered apps

| App | Wrapper | Behavior |
| --- | --- | --- |
| EffectCraft | `effectcraft-mcp` | Uses the new CLI's built-in lazy window discovery / headless fallback |
| FigCraft | `figcraft-mcp` | Uses the new CLI's built-in lazy window discovery / headless fallback |
| PhotoCraft | `photocraft-mcp` | Uses the new CLI's built-in lazy window discovery / headless fallback |
| VectorCraft | `vectorcraft-mcp` | Uses the new CLI's built-in lazy window discovery / headless fallback |
| FilmCraft | `filmcraft-mcp` | Small lazy proxy: finds the running app's control port per call; otherwise headless |

## Files

- `bin/*-mcp` — OpenCode MCP command wrappers.
- `bin/filmcraft-lazy-mcp.py` — persistent lazy proxy for FilmCraft 0.21.
- `bin/ensure-filmcraft-desktop.py` — restores FilmCraft's desktop `Exec` if an update resets it.
- `desktop/ai.storyteller.filmcraft.desktop` — FilmCraft launcher template with `--control 0`.
- `systemd/filmcraft-desktop-guard.*` — user timer/path units that run the desktop guard.
- `examples/opencode.mcp.example.json` — MCP entries to merge into `~/.config/opencode/opencode.json`.
- `install.sh` — installs files and enables the guard.

## Install

Requirements: Flatpak apps, OpenCode, Python 3, systemd user session.

```bash
./install.sh
```

Then merge the printed MCP entries into `~/.config/opencode/opencode.json` (or copy from `examples/opencode.mcp.example.json` and replace `/home/YOUR_USER`).

Restart OpenCode fully once so the MCP connections reload.

## Notes

- FilmCraft 0.21 needs `--control` for live-window automation. Its desktop entry is kept in control mode by the systemd guard.
- The FilmCraft token is generated locally at `~/.config/filmcraft/control-token` (mode 600) and passed through `flatpak override --user --env=...`, never stored in this repo.
- Other apps use their original desktop launch entries; no desktop override is needed for them.
- FilmCraft uses `"protocol": "legacy"` in OpenCode because its 0.21 CLI does not speak the 2026-07-28 MCP result fields.
