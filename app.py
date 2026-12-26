"""Authenticated Streamable HTTP gateway for the official MCP for Blender server."""
import hmac
import json
import os

import blender_mcp.server as blender_server
from mcp.server.transport_security import TransportSecuritySettings

TOKEN = os.environ.get("MCP_API_TOKEN", "")
if len(TOKEN) < 32:
    raise RuntimeError("Set MCP_API_TOKEN to a random secret of at least 32 characters.")

# Allow the existing Render hostname and GitHub Codespaces forwarded-port hosts.
# Codespaces hostnames are generated per workspace and use app.github.dev.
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

# FastMCP 1.26 stores transport security in its settings; its wrapper
# streamable_http_app() does not accept transport_security as a call argument.
blender_server.mcp.settings.transport_security = transport_security
mcp_app = blender_server.mcp.streamable_http_app()


class Gateway:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        # Forward lifespan events so FastMCP runs its startup/shutdown hooks,
        # including the initial Blender connectivity check.
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return

        if scope["type"] == "http" and scope.get("path") == "/healthz":
            body = json.dumps({"status": "ok", "service": "blender-mcp-cloud"}).encode()
            await send({
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
            })
            await send({"type": "http.response.body", "body": body})
            return

        headers = dict(scope.get("headers", []))
        auth = headers.get(b"authorization", b"").decode("latin1")
        supplied = auth[7:] if auth.startswith("Bearer ") else ""
        if not supplied or not hmac.compare_digest(supplied, TOKEN):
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
