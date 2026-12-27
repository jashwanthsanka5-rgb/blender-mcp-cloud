"""Authenticated Streamable HTTP gateway for Blender MCP and private Supabase Storage."""
import asyncio
import hmac
import json
import os
import socket
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import blender_mcp.server as blender_server
from mcp.server.transport_security import TransportSecuritySettings

transport_security = TransportSecuritySettings(
    allowed_hosts=[
        "blender-mcp-cloud.onrender.com", "blender-mcp-cloud.onrender.com:*",
        "*.app.github.dev", "*.app.github.dev:*",
        "localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*",
    ]
)
blender_server.mcp.settings.transport_security = transport_security
mcp_app = blender_server.mcp.streamable_http_app()


class Gateway:
    def __init__(self, app):
        self.app = app

    async def _send(self, send, status, body, content_type=b"application/json", extra_headers=()):
        headers = [
            (b"content-type", content_type),
            (b"content-length", str(len(body)).encode()),
            (b"cache-control", b"no-store"),
            *extra_headers,
        ]
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    async def _storage(self, scope, receive, send):
        path = scope.get("path", "")
        method = scope.get("method", "GET").upper()
        base = "/storage/"
        supabase_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
        service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
        bucket = os.environ.get("SUPABASE_BUCKET", "blender-assets")

        if path == "/storage/healthz":
            configured = bool(supabase_url and service_key and bucket)
            body = json.dumps({
                "storage_configured": configured,
                "provider": "supabase",
                "bucket": bucket,
            }).encode()
            await self._send(send, 200, body)
            return True

        if not (path.startswith(base + "upload/") or path.startswith(base + "download/")):
            return False
        if not (supabase_url and service_key and bucket):
            await self._send(send, 503, b'{"error":"Supabase Storage is not configured on this service."}')
            return True

        operation, object_path = path[len(base):].split("/", 1)
        parts = object_path.split("/")
        if (not object_path or any(part in ("", ".", "..") for part in parts)
                or any(ord(ch) < 32 for ch in object_path)):
            await self._send(send, 400, b'{"error":"Invalid storage object path."}')
            return True
        if operation == "upload" and method != "POST":
            await self._send(send, 405, b'{"error":"Use POST to upload."}')
            return True
        if operation == "download" and method != "GET":
            await self._send(send, 405, b'{"error":"Use GET to download."}')
            return True

        payload_file = None
        payload_size = 0
        if operation == "upload":
            payload_file = tempfile.TemporaryFile()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    payload_file.close()
                    return True
                chunk = message.get("body", b"")
                payload_size += len(chunk)
                if payload_size > 45 * 1024 * 1024:
                    payload_file.close()
                    await self._send(send, 413, b'{"error":"Upload limit is 45 MiB."}')
                    return True
                payload_file.write(chunk)
                if not message.get("more_body", False):
                    payload_file.seek(0)
                    break

        encoded_path = "/".join(quote(part, safe="") for part in parts)
        url = f"{supabase_url}/storage/v1/object/{quote(bucket, safe='')}/{encoded_path}"
        headers = {"Authorization": f"Bearer {service_key}", "apikey": service_key}
        if operation == "upload":
            incoming = dict(scope.get("headers", []))
            headers["Content-Type"] = incoming.get(
                b"content-type", b"application/octet-stream"
            ).decode("latin1")
            headers["x-upsert"] = "true"
            headers["Content-Length"] = str(payload_size)
            request = Request(url, data=payload_file, headers=headers, method="POST")
        else:
            request = Request(url, headers=headers, method="GET")

        def fetch():
            try:
                with urlopen(request, timeout=60) as upstream:
                    return (
                        upstream.status,
                        upstream.read(),
                        upstream.headers.get("Content-Type", "application/octet-stream"),
                    )
            except HTTPError as error:
                return error.code, error.read(2048), "application/json"
            except (URLError, TimeoutError):
                return 502, b'{"error":"Supabase Storage request failed."}', "application/json"

        status, body, content_type = await asyncio.to_thread(fetch)
        if payload_file is not None:
            payload_file.close()
        await self._send(send, status, body, content_type.encode("latin1", "replace"))
        return True

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return

        token = os.environ.get("MCP_API_TOKEN", "")
        configured = len(token) >= 32

        if scope["type"] == "http" and scope.get("path") == "/healthz":
            blender_ready = False
            if configured:
                try:
                    with socket.create_connection(
                        (os.getenv("BLENDER_HOST", "127.0.0.1"), int(os.getenv("BLENDER_PORT", "9876"))),
                        timeout=1.0,
                    ):
                        blender_ready = True
                except OSError:
                    blender_ready = False
            healthy = configured and blender_ready
            body = json.dumps({
                "status": "ok" if healthy else ("waiting_for_secret" if not configured else "blender_unavailable"),
                "service": "blender-mcp-cloud",
                "token_configured": configured,
                "blender_connected": blender_ready,
            }).encode()
            await self._send(send, 200 if healthy else 503, body)
            return

        if not configured:
            await self._send(
                send, 503,
                b'{"error":"MCP_API_TOKEN is not configured on this service."}',
            )
            return

        headers = dict(scope.get("headers", []))
        auth = headers.get(b"authorization", b"").decode("latin1")
        supplied = auth[7:] if auth.startswith("Bearer ") else ""
        if not supplied or not hmac.compare_digest(supplied, token):
            await self._send(
                send, 401, b'{"error":"Unauthorized"}',
                extra_headers=((b"www-authenticate", b"Bearer"),),
            )
            return

        if scope["type"] == "http":
            handled = await self._storage(scope, receive, send)
            if handled:
                return
        await self.app(scope, receive, send)


app = Gateway(mcp_app)
