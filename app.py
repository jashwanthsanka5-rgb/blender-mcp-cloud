"""Authenticated Streamable HTTP gateway for the official MCP for Blender server."""
import hmac
import json
import os
import socket

import blender_mcp.server as blender_server
from mcp.server.transport_security import TransportSecuritySettings

# Read the secret per request so the gateway can start even when a Codespaces
# secret is temporarily unavailable during container startup. MCP stays closed
# until a valid secret is present.
transport_security = TransportSecuritySettings(
    allowed_hosts=[
        "blender-mcp-cloud.onrender.com",
        "blender-mcp-cloud.onrender.com:*",
        "*.app.github.dev",
        "*.app.github.dev:*",
        "localhost",
        "localhost:*",
        "127.0.0.1",
        "127.0.0.1:*",
    ]
)
blender_server.mcp.settings.transport_security = transport_security
mcp_app = blender_server.mcp.streamable_http_app()


class Gateway:
    def __init__(self, app):
        self.app = app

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
            await send({
                "type": "http.response.start",
                "status": 200 if healthy else 503,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
            })
            await send({"type": "http.response.body", "body": body})
            return

        if not configured:
            body = b'{"error":"MCP_API_TOKEN is not available to this Codespace. Configure the existing Codespaces secret and restart the Codespace."}'
            await send({
                "type": "http.response.start",
                "status": 503,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
            })
            await send({"type": "http.response.body", "body": body})
            return

        headers = dict(scope.get("headers", []))
        auth = headers.get(b"authorization", b"").decode("latin1")
        supplied = auth[7:] if auth.startswith("Bearer ") else ""
        if not supplied or not hmac.compare_digest(supplied, token):
            body = b'{"error":"Unauthorized"}'
            await send({
                "type": "http.response.start",
                "status": 401,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"www-authenticate", b"Bearer")],
            })
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


app = Gateway(mcp_app)
