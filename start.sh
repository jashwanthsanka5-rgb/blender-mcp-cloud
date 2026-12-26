#!/bin/sh
set -eu

# The Blender MCP add-on refuses Blender's background (-b) mode.
# Run the normal GUI process under a virtual X display for headless hosting.
ADDON_DIR="${BLENDERMCP_ADDONS_DIR:-/home/vscode/.config/blender/5.0/scripts/addons}"
BLENDER_USER_CONFIG="${BLENDER_USER_CONFIG:-/home/vscode/.config/blender}"
export BLENDER_USER_CONFIG

if [ ! -f "$ADDON_DIR/blender_mcp.py" ]; then
  echo "Blender MCP add-on not found at: $ADDON_DIR/blender_mcp.py"
  echo "Set BLENDERMCP_ADDONS_DIR to the folder containing blender_mcp.py."
  exit 1
fi

echo "Starting Blender GUI under Xvfb with add-on from $ADDON_DIR"
xvfb-run -a blender --factory-startup --python-expr \
  "import bpy, sys; sys.path.insert(0, '$ADDON_DIR'); bpy.ops.preferences.addon_enable(module='blender_mcp'); bpy.ops.blendermcp.start_server()" \
  >/tmp/blender.log 2>&1 &
BLENDER_PID=$!

tail -n +1 -f /tmp/blender.log &
TAIL_PID=$!

cleanup() {
  kill "$BLENDER_PID" "$TAIL_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

sleep 20
if ! kill -0 "$BLENDER_PID" 2>/dev/null; then
  echo "Blender exited during startup. See Blender log above."
  exit 1
fi

exec python3 -m uvicorn app:app --host 0.0.0.0 --port "${PORT:-10000}" --timeout-keep-alive 300
