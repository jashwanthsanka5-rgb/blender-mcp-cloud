#!/bin/sh
set -eu

# Start Blender with the official add-on loaded directly from its installed
# file. The separate mcp-for-blender Python package has the same module name,
# so put Blender's add-ons directory first and register the add-on explicitly.
xvfb-run -a blender --factory-startup --python-expr \
  "import sys; sys.path.insert(0, '/usr/lib/python3/dist-packages'); sys.path.insert(0, '/root/.config/blender/3.4/scripts/addons'); import requests; import blender_mcp; blender_mcp.register()" \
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
