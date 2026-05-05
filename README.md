# crisp-mcp

FastMCP server for the Crisp REST API using direct HTTP requests to
`https://api.crisp.chat/v1`.

This project is REST-only, Website Token-only, and single-workspace. It does not
use `python-crisp-api` / `crisp-api`, does not persist credentials, and does not
enable destructive operations by default.

## Setup

```bash
uv sync
uv run python -m crisp_mcp --version
```

Run the server over stdio:

```bash
uv run python -m crisp_mcp
```

Select a non-local environment:

```bash
uv run python -m crisp_mcp --env staging
uv run python -m crisp_mcp --env production
```

## Configuration

`CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, and `CRISP_WEBSITE_ID` are mandatory. The
server fails before startup if any of them are missing or blank.

Credentials can be loaded from environment-specific dotenv files:

```bash
cp .env.local.example .env.local
cp .env.staging.example .env.staging
cp .env.production.example .env.production
```

Fill each file with the matching Crisp Website Token and workspace:

```dotenv
CRISP_TOKEN_ID=...
CRISP_TOKEN_KEY=...
CRISP_WEBSITE_ID=...
CRISP_API_BASE_URL=https://api.crisp.chat/v1
CRISP_TIMEOUT_SECONDS=10
CRISP_ALLOW_WRITES=false
CRISP_ALLOW_DESTRUCTIVE=false
CRISP_MCP_AUTH_MODE=off
CRISP_MCP_BEARER_TOKEN=
CRISP_MCP_AUTH_CLIENT_ID=crisp-mcp-dev-client
CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP=false
```

By default the server loads `.env.local` if it exists. Set `CRISP_ENV` to
`local`, `staging`, or `production` to select another file when the server is
imported directly by FastMCP:

```bash
CRISP_ENV=staging uv run fastmcp list src/crisp_mcp/server.py --json --resources
```

`CRISP_ENV_FILE=/absolute/path/to/file` can be used for a one-off explicit
dotenv path. Real OS environment variables override values from dotenv files.
The real `.env`, `.env.local`, `.env.staging`, and `.env.production` files are
ignored by git.

Crisp Website Tokens are generated from the Crisp workspace settings. Use a
Website Token for this server; Plugin Token and multi-workspace Marketplace
flows are outside this implementation scope.

## Required Website Configuration

Each `crisp-mcp` instance is bound to one Crisp workspace through
`CRISP_WEBSITE_ID`. The `website_id` path parameter is owned by the server:
omit it from tool `path_params`, and provide only the remaining path parameters
listed in `client_required_path_parameters`.

## MCP Client Config

An example stdio config is available in `mcp.json.example`.

An example remote Streamable HTTP config is available in
`mcp.remote.json.example`. Remote clients must send:

```http
Authorization: Bearer <CRISP_MCP_BEARER_TOKEN>
```

## Cloudflare Tunnel Testing

For remote Streamable HTTP testing, this repository includes a local
Cloudflare Tunnel helper for:

```text
https://crisp-mcp-dev.neatlyhealth.app/mcp
```

Prerequisites:

- `cloudflared`, `uv`, and `python` available on `PATH`.
- Cloudflare account access to the `neatlyhealth.app` zone.
- Local Cloudflare tunnel credentials created with:

```bash
cloudflared tunnel login
cp ~/.cloudflared/cert.pem ~/.cloudflared/cert-neatlyhealth-app.pem
```

The script uses `~/.cloudflared/cert-neatlyhealth-app.pem` by default so developers
can keep separate Cloudflare origin certificates for different zones or
accounts. Override it with `CRISP_MCP_ORIGINCERT` when needed:

```bash
CRISP_MCP_ORIGINCERT=~/.cloudflared/cert-neatlyhealth-app.pem \
  scripts/crisp-mcp-tunnel.sh setup
```

Before creating tunnels or DNS routes, the script validates that the selected
origin certificate belongs to the expected zone, `neatlyhealth.app`. If you know the
zone ID and want to avoid the zone-name lookup, set `CRISP_MCP_ZONE_ID`.

Preview the generated config and commands without contacting Cloudflare:

```bash
scripts/crisp-mcp-tunnel.sh dry-run
scripts/crisp-mcp-tunnel.sh dry-run --origin-service http://127.0.0.1:8123
```

The tunnel is a dev-server access path for other agents, not the auth layer.
Local MCP auth is enforced by the FastMCP server. Before starting HTTP or the
tunnel, set a shared bearer token:

```bash
export CRISP_MCP_AUTH_MODE=shared-bearer
export CRISP_MCP_BEARER_TOKEN="$(openssl rand -hex 32)"
```

Direct HTTP startup fails closed without those variables:

```bash
uv run python -m crisp_mcp \
  --transport streamable-http \
  --host 127.0.0.1 \
  --port 8300 \
  --path /mcp
```

`CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP=true` is only for non-tunneled local
debugging. The tunnel helper rejects that bypass.

Create or reuse the named tunnel, route DNS, write
`.cloudflared/crisp-mcp-dev.yml`, and validate the ingress rules:

```bash
scripts/crisp-mcp-tunnel.sh setup
```

Start the local FastMCP Streamable HTTP server on `127.0.0.1:8300` and then
start the Cloudflare Tunnel:

```bash
scripts/crisp-mcp-tunnel.sh run
```

Remote agents should connect to:

```text
https://crisp-mcp-dev.neatlyhealth.app/mcp
```

with:

```http
Authorization: Bearer <CRISP_MCP_BEARER_TOKEN>
```

Tunnel auth smoke checks:

```bash
curl -i "https://crisp-mcp-dev.neatlyhealth.app/mcp"
curl -i -H "Authorization: Bearer wrong-token" \
  "https://crisp-mcp-dev.neatlyhealth.app/mcp"
curl -i \
  -H "Authorization: Bearer ${CRISP_MCP_BEARER_TOKEN}" \
  -H "Accept: application/json, text/event-stream" \
  -H "Content-Type: application/json" \
  --data '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' \
  "https://crisp-mcp-dev.neatlyhealth.app/mcp"
```

The first two requests should return `401`. The last request should not return
`401`; use a real MCP client with the same header for full initialize/list-tools
verification.

For split-terminal debugging, run either side directly:

```bash
scripts/crisp-mcp-tunnel.sh server
scripts/crisp-mcp-tunnel.sh tunnel
```

The DNS route must be created for exactly `crisp-mcp-dev.neatlyhealth.app`. If
`cloudflared` reports an appended hostname under another zone, run
`cloudflared tunnel login` again with access to the `neatlyhealth.app` zone and copy
the resulting cert to `~/.cloudflared/cert-neatlyhealth-app.pem`.

By default, the tunnel routes `crisp-mcp-dev.neatlyhealth.app` to
`http://127.0.0.1:8300`. To route to another local service:

```bash
scripts/crisp-mcp-tunnel.sh setup --origin-service http://127.0.0.1:8123
scripts/crisp-mcp-tunnel.sh run --origin-service http://127.0.0.1:8123 --skip-server
```

Use the same `--origin-service` value for `setup` and `run`; the generated
Cloudflare config controls where tunnel traffic is routed, while `run` waits
for that origin before starting `cloudflared`.

The generated `.cloudflared/` config is ignored by git. Cloudflare tunnel
credentials stay under `~/.cloudflared/`; do not commit them.

## Operation Discovery

The local catalog is sourced from the Crisp REST API Reference V1 page updated
on March 18, 2026:

https://docs.crisp.chat/references/rest-api/v1/

Catalog entries include endpoints whose documented tier list contains
`website`; user-only and plugin-only endpoints are excluded. The catalog
currently contains 152 Website Token-compatible operations.

Examples:

```bash
uv run fastmcp call src/crisp_mcp/server.py crisp_list_operations safety=read --json
uv run fastmcp call src/crisp_mcp/server.py crisp_get_operation operation_id=get.a.website --json
```

## Calling Operations

Read-only calls use `crisp_call_read_operation`:

```bash
uv run fastmcp call src/crisp_mcp/server.py crisp_call_read_operation \
  --input-json '{"operation_id":"get.a.website"}' \
  --json
```

For operation paths with other parameters, provide only client-required values:

```bash
uv run fastmcp call src/crisp_mcp/server.py crisp_call_read_operation \
  --input-json '{"operation_id":"list.conversations","path_params":{"page_number":"1"}}' \
  --json
```

If an operation path needs `{website_id}`, the server always uses
`CRISP_WEBSITE_ID` from the selected dotenv file or OS environment. Client input
that includes `website_id` is rejected locally.

## Pagination Constraints

For `list.conversations` and `list.people.profiles`, omit `per_page` to use
Crisp's default page size, or pass an integer from `20` through `50`. Values
outside that range are rejected locally before any Crisp API request is sent.

Routine writes use `crisp_call_write_operation` and require:

```bash
export CRISP_ALLOW_WRITES="true"
```

Destructive calls use `crisp_call_destructive_operation` and require both:

```bash
export CRISP_ALLOW_DESTRUCTIVE="true"
```

and `"confirm_destructive": true` in the tool input.

Destructive classification includes all `DELETE` operations plus high-impact
mutations such as purge, unsubscribe, block/remove, key roll, scheduled
deletion, abort, and dispatch-like actions.

## Developer Commands

```bash
uv run ruff check .
uv run pytest
uv run python -m crisp_mcp --version
uv run fastmcp list src/crisp_mcp/server.py --json --resources
```

Live read-only smoke testing requires real Crisp credentials and should only be
run against the intended workspace.

Without credentials, the live test is skipped:

```bash
uv run pytest tests/test_live_read_only.py -m live
```

With credentials exported, the same command performs one `get.a.website`
read-only request and prints no token values.

Live tunnel auth smoke testing is also skipped unless the tunnel URL and bearer
token are exported:

```bash
export CRISP_MCP_LIVE_TUNNEL_URL="https://crisp-mcp-dev.neatlyhealth.app/mcp"
export CRISP_MCP_BEARER_TOKEN="..."
uv run pytest tests/test_live_tunnel_auth.py -m live
```
