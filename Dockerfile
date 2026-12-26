FROM python:3.11-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    BLENDER_HOST=127.0.0.1 \
    BLENDER_PORT=9876 \
    BLENDER_USER_CONFIG=/root/.config/blender

RUN apt-get update && apt-get install -y --no-install-recommends \
    blender xvfb xauth libgl1 libxi6 libxrender1 libxkbcommon0 libsm6 libxext6 \
    curl ca-certificates && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "mcp-for-blender>=2.7.0" "uvicorn[standard]>=0.30"

RUN mcp-for-blender install-addon

WORKDIR /app
COPY app.py start.sh ./
RUN chmod +x /app/start.sh

EXPOSE 10000
CMD ["/app/start.sh"]
