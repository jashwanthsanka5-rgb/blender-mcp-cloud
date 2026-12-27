#!/bin/sh
set -eu

# Blender MCP needs a GUI event loop. Xvfb provides a virtual display.
ADDON_DIR="${BLENDERMCP_ADDONS_DIR:-/home/vscode/.config/blender/5.0/scripts/addons}"
BLENDER_USER_CONFIG="${BLENDER_USER_CONFIG:-/home/vscode/.config/blender}"
export BLENDER_USER_CONFIG
# Debian installs python3-requests into dist-packages; Blender’s bundled Python
# does not always include that directory, so expose it to the add-on import.
export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}/usr/lib/python3/dist-packages"
export LIBGL_ALWAYS_SOFTWARE=1
export GALLIUM_DRIVER=llvmpipe
export MESA_GL_VERSION_OVERRIDE=4.5
export MESA_GLSL_VERSION_OVERRIDE=450
# Keep native thread pools and glibc arenas small on the 512 MiB free instance.
export MALLOC_ARENA_MAX=2
export MALLOC_TRIM_THRESHOLD_=131072
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1

if [ ! -f "$ADDON_DIR/blender_mcp.py" ]; then
  echo "Blender MCP add-on not found at: $ADDON_DIR/blender_mcp.py"
  exit 1
fi

echo "Starting Blender GUI under software-rendered Xvfb with add-on from $ADDON_DIR"
xvfb-run -a -s "-screen 0 640x480x16 +extension GLX +render -noreset" \
  blender --threads 1 --noaudio --factory-startup --python-expr \
  "import bpy, sys; sys.path.insert(0, '/usr/lib/python3/dist-packages'); sys.path.insert(0, '$ADDON_DIR'); import requests; bpy.ops.preferences.addon_enable(module='blender_mcp'); bpy.ops.blendermcp.start_server()" \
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
