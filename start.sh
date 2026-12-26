#!/bin/sh
set -eu

# Start the Blender GUI in a virtual X display. The official add-on creates
# the local TCP command server used by the official MCP server.
xvfb-run -a blender --factory-startup --python-expr \
  "import bpy; bpy.ops.preferences.addon_enable(module='blender_mcp')" \
  >/tmp/blender.log 2>&1 &
BLENDER_PID=$!

# Forward Blender startup and add-on diagnostics to Render application logs.
tail -n +1 -f /tmp/blender.log &
TAIL_PID=$!

cleanup() {
  kill "$BLENDER_PID" "$TAIL_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Give Blender and its add-on time to initialize before accepting MCP calls.
sleep 15
exec uvicorn app:app --host 0.0.0.0 --port "${PORT:-10000}" --timeout-keep-alive 300
