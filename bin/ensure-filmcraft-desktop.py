#!/usr/bin/env python3
"""Keep FilmCraft's local .desktop file in control mode.

Flatpak/ArtCraft updates can rewrite the desktop entry. This restores only the
Exec line, leaving every other field alone.
"""
import os
import sys

HOME = os.path.expanduser("~")
USER_DESKTOP = os.path.join(
    os.environ.get("XDG_DATA_HOME", os.path.join(HOME, ".local/share")),
    "applications",
    "ai.storyteller.filmcraft.desktop",
)
EXPORT_DESKTOP = os.path.join(
    HOME, ".local/share/flatpak/exports/share/applications",
    "ai.storyteller.filmcraft.desktop",
)

# FilmCraft 0.21 needs --control for live MCP. Token comes from flatpak override.
EXPECTED_EXEC = (
    "Exec=sh -c 'exec /usr/bin/flatpak run --branch=stable --arch=x86_64 "
    "--command=filmcraft --file-forwarding ai.storyteller.filmcraft "
    "--control 0 \"$@\"' @@ %F @@"
)


def main():
    if not os.path.exists(USER_DESKTOP):
        if not os.path.exists(EXPORT_DESKTOP):
            return 0
        os.makedirs(os.path.dirname(USER_DESKTOP), exist_ok=True)
        with open(EXPORT_DESKTOP, "r", encoding="utf-8") as f:
            content = f.read()
    else:
        with open(USER_DESKTOP, "r", encoding="utf-8") as f:
            content = f.read()

    lines = content.splitlines(keepends=True)
    changed = False
    found = False
    for i, line in enumerate(lines):
        if line.startswith("Exec="):
            found = True
            if line.rstrip("\n") != EXPECTED_EXEC:
                lines[i] = EXPECTED_EXEC + "\n"
                changed = True
            break
    if not found:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.append(EXPECTED_EXEC + "\n")
        changed = True

    if changed or not os.path.exists(USER_DESKTOP):
        with open(USER_DESKTOP, "w", encoding="utf-8") as f:
            f.writelines(lines)
        print("filmcraft desktop guard: restored control Exec", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
