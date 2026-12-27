FROM python:3.11-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    BLENDER_HOST=127.0.0.1 \
    BLENDER_PORT=9876 \
    BLENDER_USER_CONFIG=/root/.config/blender \
    BLENDERMCP_ADDONS_DIR=/root/.config/blender/3.4/scripts/addons \
    LIBGL_ALWAYS_SOFTWARE=1 \
    GALLIUM_DRIVER=llvmpipe \
    MESA_GL_VERSION_OVERRIDE=4.5 \
    MESA_GLSL_VERSION_OVERRIDE=450

RUN apt-get update && apt-get install -y --no-install-recommends \
    blender xvfb xauth libgl1 libglx-mesa0 libgl1-mesa-dri mesa-utils \
    libxi6 libxrender1 libxkbcommon0 libsm6 libxext6 \
    python3-requests python3-numpy curl ca-certificates && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "mcp-for-blender==2.7.0" "uvicorn[standard]>=0.30"

RUN mkdir -p "$BLENDERMCP_ADDONS_DIR" && mcp-for-blender install-addon

WORKDIR /app
COPY app.py start.sh ./
RUN chmod +x /app/start.sh

EXPOSE 10000
CMD ["/app/start.sh"]
