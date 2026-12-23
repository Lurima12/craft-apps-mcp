#!/usr/bin/env bash
set -euo pipefail
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Install files + app settings (same as normal install), then configure common MCP clients.
"$REPO_DIR/install.sh"
python3 "$REPO_DIR/bin/craft-configure-clients.py"

echo
echo "Universal MCP server command: ${HOME}/.local/bin/craft-apps-mcp"
