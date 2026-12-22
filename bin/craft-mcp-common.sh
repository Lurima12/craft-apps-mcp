# shellcheck shell=bash
# Shared backend launcher for Craft Apps MCP wrappers.
# Supports: Flatpak (default), native .deb/.rpm CLI, and AppImage via env override.

craft_exec_mcp() {
  local app="$1" app_id="$2" cli_bin="$3"
  shift 3

  local upper override_var alt_var cli_override backend appimage_var alt_img appimage
  upper="$(printf '%s' "$app" | tr '[:lower:]' '[:upper:]')"
  override_var="CRAFT_${upper}_CLI"
  alt_var="${upper}_CLI"
  cli_override="${!override_var:-${!alt_var:-}}"

  appimage_var="CRAFT_${upper}_APPIMAGE"
  alt_img="${upper}_APPIMAGE"
  appimage="${!appimage_var:-${!alt_img:-}}"
  backend="${CRAFT_BACKEND:-auto}"

  if [ -n "$cli_override" ]; then
    exec "$cli_override" mcp "$@"
  fi

  case "$backend" in
    auto)
      if flatpak info "$app_id" >/dev/null 2>&1; then
        exec flatpak run --command="$cli_bin" "$app_id" mcp "$@"
      fi
      if command -v "$cli_bin" >/dev/null 2>&1; then
        exec "$cli_bin" mcp "$@"
      fi
      if [ -n "$appimage" ] && [ -x "$appimage" ]; then
        exec "$appimage" mcp "$@"
      fi
      echo "Error: $app not found. Install Flatpak ($app_id), native $cli_bin (.deb/.rpm), or set CRAFT_${upper}_CLI / CRAFT_${upper}_APPIMAGE." >&2
      exit 1
      ;;
    flatpak)
      if ! flatpak info "$app_id" >/dev/null 2>&1; then
        echo "Error: Flatpak app $app_id is not installed." >&2
        exit 1
      fi
      exec flatpak run --command="$cli_bin" "$app_id" mcp "$@"
      ;;
    native|deb|rpm)
      if command -v "$cli_bin" >/dev/null 2>&1; then
        exec "$cli_bin" mcp "$@"
      fi
      echo "Error: $cli_bin not found in PATH (CRAFT_BACKEND=$backend)." >&2
      exit 1
      ;;
    appimage)
      if [ -n "$appimage" ] && [ -x "$appimage" ]; then
        exec "$appimage" mcp "$@"
      fi
      echo "Error: set CRAFT_${upper}_APPIMAGE to an executable AppImage or CLI-capable path." >&2
      exit 1
      ;;
    *)
      echo "Error: unknown CRAFT_BACKEND=$backend (use auto|flatpak|native|appimage)." >&2
      exit 1
      ;;
  esac
}
