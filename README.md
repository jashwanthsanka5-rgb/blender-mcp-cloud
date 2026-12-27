# Blender MCP Cloud

A cloud-hosted, bearer-token-protected Streamable HTTP endpoint for the official
[ahujasid/mcp-for-blender](https://github.com/ahujasid/mcp-for-blender) server.

## Render deployment

Create a Render **Web Service** from this repository:

- Runtime: Docker
- Region: Singapore
- Plan: Free for a gateway/runtime experiment (not recommended for sustained Blender workloads)
- Health check path: `/healthz`
- Environment variable: `MCP_API_TOKEN` = a unique random secret of at least 32 characters
- Do not commit the token to GitHub.

After deployment, the MCP endpoint is `https://YOUR-SERVICE.onrender.com/mcp`.
The health endpoint is `https://YOUR-SERVICE.onrender.com/healthz`.

## Claude

Add a remote custom connector in Claude using the Streamable HTTP URL above and
the bearer token as its authorization credential. Configure the connector on
Claude web first; then use that connector from the mobile app if it is available
for your account.

## Important limitations

- This container launches Blender with a virtual X display because the official
  add-on requires a GUI-capable Blender process; headless `blender -b` is not
  sufficient for the official integration.
- Render Free instances can sleep and have limited memory/CPU. Blender may fail
  to start or may be stopped under resource pressure. A paid instance or a
  dedicated GPU/desktop host may be required for reliable use.
- This is an experimental single-instance setup. It is not a persistent,
  production-grade Blender workstation.
- The gateway exposes powerful Blender scene and Python execution tools.
  Keep the bearer token private and rotate it if exposed.


## GitHub Codespaces (free-allowance alternative)

This repository includes a Codespaces devcontainer. To run it without Render:

1. Open the repository on GitHub and choose **Code → Codespaces → Create codespace on main**.
2. Before starting, add a Codespaces secret named `MCP_API_TOKEN` under GitHub Settings → Secrets and variables → Codespaces. Use a random secret of at least 32 characters. Do not commit it.
3. Wait for the devcontainer to finish building. It starts Blender and the MCP gateway automatically.
4. In the Codespaces **Ports** tab, set port `10000` visibility to **Private** if Claude can access it through your account's supported connector flow; otherwise use the visibility option required by your connector and keep the bearer token secret. Copy the forwarded HTTPS URL.
5. The MCP endpoint is the forwarded URL with `/mcp` appended. The health endpoint is the same URL with `/healthz`.
6. Check the health endpoint, then test the MCP connection before replacing the Render URL in Claude.

Codespaces usage is subject to GitHub's free monthly quota and account eligibility. The workspace is not continuously available: it can stop when idle, and you must start it again when needed. The actual forwarded URL is generated only after the Codespace is created.

## Local build

```bash
docker build -t blender-mcp-cloud .
docker run --rm -p 10000:10000 -e MCP_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" blender-mcp-cloud
```

## Private Supabase Storage bridge

The gateway can store Blender project files and render outputs in a private Supabase
Storage bucket. Storage requests use the same bearer token as the MCP endpoint;
the Supabase service-role key remains server-side and is never returned by the API.

Configure these environment variables in the Render service (do not commit them):
- `SUPABASE_URL`: the Supabase project URL.
- `SUPABASE_SERVICE_ROLE_KEY`: the project's service-role secret. Treat it like a
  root password; only an owner/guardian should enter it directly in Render.
- `SUPABASE_BUCKET`: private bucket name; defaults to `blender-assets`.

Create the bucket as **private** in Supabase first. Then set the variables in
Render → service → Environment and redeploy. The authenticated status endpoint is
`/storage/healthz`; it reports only whether configuration exists, never secret values.

Upload a file with:
```sh
curl -X POST -H "Authorization: Bearer $MCP_API_TOKEN" \
  -H "Content-Type: application/octet-stream" \
  --data-binary @scene.blend \
  "https://YOUR-SERVICE.onrender.com/storage/upload/projects/scene.blend"
```

Download it with:
```sh
curl -H "Authorization: Bearer $MCP_API_TOKEN" \
  -o scene.blend \
  "https://YOUR-SERVICE.onrender.com/storage/download/projects/scene.blend"
```

The bridge currently supports authenticated upload and download, with a 45 MiB
request limit. It does not increase Blender's RAM; render memory is still consumed
by the Render instance. Supabase is for persistence and file transfer, not compute.
