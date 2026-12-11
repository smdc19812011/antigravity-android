#!/system/bin/sh
# start-mcp.sh - launches the device-hub MCP stdio server using the bundled
# Node.js LTS toolchain (no network fetch, no npm install -- zero dependencies).
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
PLUGIN_DIR="$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)"

if [ -z "${HOME:-}" ]; then
    case "$PLUGIN_DIR" in
        */.gemini/*) HOME="${PLUGIN_DIR%%/.gemini/*}" ;;
        *) HOME="/data/user/0/com.agy/files" ;;
    esac
fi
PREFIX="${PREFIX:-$HOME/usr}"

export HOME PREFIX
export PATH="$PREFIX/bin:/system/bin"

exec "$PREFIX/bin/node" "$SCRIPT_DIR/../server.js"
