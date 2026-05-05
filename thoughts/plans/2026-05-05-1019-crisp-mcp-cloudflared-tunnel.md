# Crisp MCP Cloudflared Tunnel Script Implementation Plan

date: 2026-05-05 10:19 PDT
git_commit: unavailable (repository has no HEAD commit)
branch: trunk
repository: crisp-mcp
topic: crisp-mcp-cloudflared-tunnel
tags: [plan, mcp, fastmcp, cloudflared, tunnel, dev]
status: in_progress

## Overview

Add a local development script that sets up and runs a Cloudflare Tunnel for testing this FastMCP server at:

```text
https://crisp-mcp-dev.neatlyhealth.app/mcp
```

The script should use `cloudflared`, a named locally-managed tunnel, and a generated ingress config that maps `crisp-mcp-dev.neatlyhealth.app` to a configurable local origin service. The default origin service should be the local FastMCP Streamable HTTP server at `http://127.0.0.1:8300`, but developers must be able to override it with a script argument when they are running multiple local services.

The implementation should not change the MCP tool behavior or Crisp REST behavior. This is developer tooling around the existing server.

## Current State Analysis

- [README.md](/Users/avnguyen/neatly/projects/crisp-mcp/README.md:11) documents stdio startup with `uv run python -m crisp_mcp`.
- [src/crisp_mcp/cli.py](/Users/avnguyen/neatly/projects/crisp-mcp/src/crisp_mcp/cli.py:23) already accepts `--transport` values including `http`, `sse`, and `streamable-http`, but it does not expose host, port, or path options.
- [src/crisp_mcp/server.py](/Users/avnguyen/neatly/projects/crisp-mcp/src/crisp_mcp/server.py:15) exposes module-level `mcp = create_server()`, which lets the FastMCP CLI run the server directly.
- `uv run fastmcp run --help` confirms the FastMCP CLI can run `src/crisp_mcp/server.py` with `--transport`, `--host`, `--port`, and `--path`.
- Local FastMCP is version `3.2.4`; inspected defaults are host `127.0.0.1`, port `8000`, Streamable HTTP path `/mcp`, and SSE path `/sse`.
- [mcp.json.example](/Users/avnguyen/neatly/projects/crisp-mcp/mcp.json.example:1) only documents stdio client configuration.
- [.gitignore](/Users/avnguyen/neatly/projects/crisp-mcp/.gitignore:1) does not currently ignore generated local Cloudflare Tunnel config.
- `cloudflared` is installed locally at `/opt/homebrew/bin/cloudflared`; inspected version is `2026.3.0`.
- Cloudflare docs confirm a published application maps a public hostname to a local service, DNS for locally-managed tunnels can be created with `cloudflared tunnel route dns <UUID or NAME> <hostname>`, ingress configs can route a hostname to `http://localhost:<port>`, and config validation is available through `cloudflared tunnel --config <file> ingress validate`.

## Desired End State

The repository has a developer-facing tunnel script with these default behaviors:

- Public hostname: `crisp-mcp-dev.neatlyhealth.app`
- Tunnel name: `crisp-mcp-dev`
- Local server bind: `127.0.0.1`
- Local server port: `8300`
- MCP transport: `streamable-http`
- MCP path: `/mcp`
- Local origin service for cloudflared: `--origin-service URL`, default `http://127.0.0.1:8300`
- Generated tunnel config: `.cloudflared/crisp-mcp-dev.yml`
- Cloudflare credentials remain in the user's normal `~/.cloudflared` location, not in the repository.

The normal workflow should be:

```bash
scripts/crisp-mcp-tunnel.sh setup
scripts/crisp-mcp-tunnel.sh run
```

After `run`, the tester can point a remote MCP client at `https://crisp-mcp-dev.neatlyhealth.app/mcp`. If another dev server should receive the tunneled traffic, the tester can run commands such as:

```bash
scripts/crisp-mcp-tunnel.sh setup --origin-service http://127.0.0.1:8123
scripts/crisp-mcp-tunnel.sh run --origin-service http://127.0.0.1:8123 --skip-server
```

## What We're NOT Doing

- Not switching the main server from stdio to HTTP by default.
- Not adding Cloudflare Access, WAF rules, service tokens, or Zero Trust policy automation.
- Not storing Cloudflare tunnel credentials or Crisp credentials in the repository.
- Not enabling Crisp writes or destructive operations in the script.
- Not deleting or replacing existing Cloudflare DNS records by default.
- Not using quick tunnels as the primary path, because the requested hostname must be `crisp-mcp-dev.neatlyhealth.app`.

## Design Options Considered

### Option 1: Quick Tunnel

Run:

```bash
cloudflared tunnel --url http://127.0.0.1:8300
```

Pros:

- Fastest implementation.
- No Cloudflare account setup required.
- Useful as a fallback smoke test.

Cons:

- Generates a random `trycloudflare.com` hostname, not `crisp-mcp-dev.neatlyhealth.app`.
- Cloudflare documents quick tunnels as development-only and notes they do not support SSE.
- Does not verify the real domain path the user requested.

### Option 2: Named Locally-Managed Tunnel

Create or reuse a named tunnel, create the DNS route for `crisp-mcp-dev.neatlyhealth.app`, generate a local ingress config, then run `cloudflared tunnel --config ... run ...`.

Pros:

- Matches the requested stable domain.
- Keeps tunnel config inspectable and reproducible.
- Does not require committing secrets.
- Works well for local development and manual testing.

Cons:

- Requires `cloudflared tunnel login` and Cloudflare account access for the `neatlyhealth.app` zone.
- DNS route creation may require human intervention if a conflicting record already exists.

Recommended.

### Option 3: Remotely-Managed Tunnel Token

Use a dashboard-created tunnel and run:

```bash
cloudflared tunnel run --token "$CLOUDFLARED_TUNNEL_TOKEN"
```

Pros:

- Good for shared environments and CI.
- Avoids local `cert.pem` and locally generated tunnel config.

Cons:

- Requires secure token distribution.
- Moves the hostname and ingress mapping out of the repo script, making local setup less transparent.
- Less useful as a self-service developer setup script.

## Implementation Approach

Use Option 2 as the default script path, with a small quick-tunnel fallback only if explicitly requested later.

Add one Bash script and docs:

- `scripts/crisp-mcp-tunnel.sh` - setup/run/status/help script.
- `.gitignore` - ignore generated local Cloudflare config under `.cloudflared/`.
- `README.md` - document tunnel usage, prerequisites, and MCP remote URL.
- `tests/test_tunnel_script.py` - lightweight tests for help output, defaults, and dry-run behavior.

Script subcommands:

- `help` - print usage, defaults, and required prerequisites.
- `setup` - verify prerequisites, create/reuse the tunnel, create the DNS route, write the ingress config, and validate it.
- `run` - start the local FastMCP HTTP server and the Cloudflare Tunnel, with traps to clean up child processes.
- `server` - start only the local FastMCP HTTP server.
- `tunnel` - run only `cloudflared` using the generated config.
- `status` - show local defaults and `cloudflared tunnel info` output if available.
- `dry-run` - print the commands and generated config without contacting Cloudflare.

Script options:

- `--origin-service URL` - cloudflared ingress service URL; defaults to `http://${CRISP_MCP_BIND}:${CRISP_MCP_PORT}` and may point at any locally reachable HTTP origin.
- `--skip-server` - run only the tunnel and assume the origin service is already running.

Configurable environment variables:

- `CRISP_MCP_TUNNEL_NAME`, default `crisp-mcp-dev`.
- `CRISP_MCP_HOSTNAME`, default `crisp-mcp-dev.neatlyhealth.app`.
- `CRISP_MCP_BIND`, default `127.0.0.1`.
- `CRISP_MCP_PORT`, default `8300`.
- `CRISP_MCP_PATH`, default `/mcp`.
- `CRISP_MCP_TRANSPORT`, default `streamable-http`.
- `CRISP_MCP_ORIGIN_SERVICE`, default `http://${CRISP_MCP_BIND}:${CRISP_MCP_PORT}`.
- `CRISP_MCP_CONFIG`, default `.cloudflared/${CRISP_MCP_TUNNEL_NAME}.yml`.
- `CRISP_MCP_OVERWRITE_DNS`, default `false`; only when true should the script pass Cloudflare's DNS overwrite flag.
- `CRISP_MCP_SKIP_SERVER`, default `false`; when true, `run` only starts the tunnel and assumes the local server is already running.

Important implementation details:

- Use `#!/usr/bin/env bash` with `set -euo pipefail`.
- Check `cloudflared`, `uv`, and `python` availability before setup/run.
- Check for `~/.cloudflared/cert.pem` before local tunnel management. If missing, exit with the exact command `cloudflared tunnel login`.
- Use `cloudflared tunnel list --name "$CRISP_MCP_TUNNEL_NAME" --output json` plus Python stdlib JSON parsing to detect an existing tunnel without requiring `jq`.
- Use `cloudflared tunnel create "$CRISP_MCP_TUNNEL_NAME"` only when the named tunnel does not already exist.
- Write the generated config with the tunnel UUID and credentials file path, not with a token.
- Include a required catch-all ingress rule. The service value must come from `--origin-service`, `CRISP_MCP_ORIGIN_SERVICE`, or the derived default `http://${CRISP_MCP_BIND}:${CRISP_MCP_PORT}`:

```yaml
ingress:
  - hostname: crisp-mcp-dev.neatlyhealth.app
    service: http://127.0.0.1:8300
  - service: http_status:404
```

- Validate `--origin-service` as an absolute `http://` or `https://` URL before writing the config.
- Validate the config with `cloudflared tunnel --config "$CRISP_MCP_CONFIG" ingress validate`.
- Test rule matching with `cloudflared tunnel --config "$CRISP_MCP_CONFIG" ingress rule "https://${CRISP_MCP_HOSTNAME}${CRISP_MCP_PATH}"`.
- Start the local server with:

```bash
uv run fastmcp run src/crisp_mcp/server.py \
  --transport "$CRISP_MCP_TRANSPORT" \
  --host "$CRISP_MCP_BIND" \
  --port "$CRISP_MCP_PORT" \
  --path "$CRISP_MCP_PATH"
```

- Run the tunnel with:

```bash
cloudflared tunnel --config "$CRISP_MCP_CONFIG" run "$CRISP_MCP_TUNNEL_NAME"
```

## Phase 1: Script Skeleton And Dry Run

Overview: Add the script interface, defaults, safety checks, and dry-run output without contacting Cloudflare.

Files:

- `scripts/crisp-mcp-tunnel.sh`
- `.gitignore`
- `tests/test_tunnel_script.py`

Required changes:

- [x] Create the `scripts/` directory and executable script.
- [x] Add usage/help output that documents subcommands, `--origin-service`, `--skip-server`, and environment variables.
- [x] Add strict Bash settings and shared helper functions.
- [x] Add local preflight checks for required commands.
- [x] Add `dry-run` output that renders the expected Cloudflare config, origin service, and commands.
- [x] Add `.cloudflared/` to `.gitignore`.

Automated verification:

- [x] `bash -n scripts/crisp-mcp-tunnel.sh`
- [x] `scripts/crisp-mcp-tunnel.sh help`
- [x] `scripts/crisp-mcp-tunnel.sh dry-run`
- [x] `uv run pytest tests/test_tunnel_script.py`

Manual verification:

- [x] Confirm the dry-run defaults show `crisp-mcp-dev.neatlyhealth.app`, `crisp-mcp-dev`, origin service `http://127.0.0.1:8300`, and `/mcp`.
- [x] Confirm `scripts/crisp-mcp-tunnel.sh dry-run --origin-service http://127.0.0.1:8123` renders `service: http://127.0.0.1:8123`.

## Phase 2: Tunnel Setup

Overview: Implement the idempotent setup path that creates/reuses the named tunnel, routes DNS, writes config, and validates ingress.

Files:

- `scripts/crisp-mcp-tunnel.sh`
- `README.md`
- `tests/test_tunnel_script.py`

Required changes:

- [x] Add tunnel discovery using `cloudflared tunnel list --name ... --output json`.
- [x] Add tunnel creation when no matching tunnel exists.
- [x] Add DNS route creation with conservative overwrite behavior.
- [x] Generate `.cloudflared/crisp-mcp-dev.yml` with the resolved tunnel UUID, credentials file path, and configured origin service.
- [x] Validate ingress config and rule matching.
- [x] Document prerequisite `cloudflared tunnel login` and the expected Cloudflare zone access.

Automated verification:

- [x] `bash -n scripts/crisp-mcp-tunnel.sh`
- [x] `scripts/crisp-mcp-tunnel.sh dry-run`
- [x] `uv run pytest tests/test_tunnel_script.py`
- [x] If Cloudflare credentials are available: `scripts/crisp-mcp-tunnel.sh setup`
  - Resolved after changing the active hostname and zone defaults to `crisp-mcp-dev.neatlyhealth.app` and `neatlyhealth.app`.
  - User confirmed setup is working on 2026-05-05.
  - Follow-up: the script now uses `CRISP_MCP_ORIGINCERT`, defaulting to `~/.cloudflared/cert-neatlyhealth-app.pem`, and passes `--origincert` to Cloudflare management commands so multiple zone/account certs can coexist.
  - Follow-up: the script now validates the selected origin certificate's zone before running any `cloudflared` tunnel or DNS mutation command.
  - Follow-up: the active hostname and zone defaults were changed to `crisp-mcp-dev.neatlyhealth.app` and `neatlyhealth.app`; the preferred origin cert filename is now `~/.cloudflared/cert-neatlyhealth-app.pem`.

Manual verification:

- [x] Confirm Cloudflare DNS has a CNAME for `crisp-mcp-dev.neatlyhealth.app` pointing at the tunnel's `<UUID>.cfargotunnel.com`.
- [x] Confirm `.cloudflared/crisp-mcp-dev.yml` exists locally and contains no Crisp credentials or Cloudflare token.
- [x] Confirm setup with `--origin-service http://127.0.0.1:8123` writes that exact ingress service value.

## Phase 3: Run Orchestration

Overview: Implement the local server plus tunnel runtime path.

Files:

- `scripts/crisp-mcp-tunnel.sh`
- `README.md`
- `tests/test_tunnel_script.py`

Required changes:

- [x] Add `server`, `tunnel`, and `run` subcommands.
- [x] In `run`, start FastMCP Streamable HTTP locally unless `CRISP_MCP_SKIP_SERVER=true`.
- [x] Wait for the configured origin service before starting `cloudflared`. For the default origin, this is `http://127.0.0.1:8300`; for an override, it is the explicit `--origin-service` URL.
- [x] Start `cloudflared tunnel --config ... run ...`.
- [x] If `--origin-service` points somewhere other than `http://${CRISP_MCP_BIND}:${CRISP_MCP_PORT}` and the user did not pass `--skip-server`, print a clear warning that the script will still start the FastMCP server but cloudflared will route to the overridden origin.
- [x] Add signal traps so Ctrl-C stops both `cloudflared` and the local FastMCP server.
- [x] Keep log output readable and avoid printing `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, or other secrets.

Automated verification:

- [x] `bash -n scripts/crisp-mcp-tunnel.sh`
- [x] `uv run pytest tests/test_tunnel_script.py`
- [x] `uv run fastmcp list src/crisp_mcp/server.py --json --resources`
- [x] With `CRISP_MCP_SKIP_SERVER=false`, run the script briefly and confirm the local server starts on `127.0.0.1:8300`.
  - Verified with a fake `cloudflared` shell function to avoid touching Cloudflare state; FastMCP started `streamable-http` on `http://127.0.0.1:8300/mcp` and the origin wait succeeded.
- [x] With `--origin-service http://127.0.0.1:8123 --skip-server`, confirm the tunnel config and wait check target `http://127.0.0.1:8123`.
  - Verified with a temporary config containing `service: http://127.0.0.1:8123`, a temporary local HTTP server, and a fake `cloudflared` shell function.

Manual verification:

- [ ] Run `scripts/crisp-mcp-tunnel.sh run`.
- [ ] Confirm `cloudflared` reports active connector connections.
- [ ] From a separate terminal, verify local server reachability at `http://127.0.0.1:8300/mcp`.
- [ ] Run `scripts/crisp-mcp-tunnel.sh run --origin-service http://127.0.0.1:8123 --skip-server` against a separate local server and confirm cloudflared routes to that service.
- [ ] From a remote-capable MCP client, configure Streamable HTTP URL `https://crisp-mcp-dev.neatlyhealth.app/mcp` and list tools.

## Phase 4: Documentation And Operational Notes

Overview: Document the workflow, safety posture, and common troubleshooting cases.

Files:

- `README.md`
- `mcp.json.example` or a new `mcp.remote.json.example`

Required changes:

- Add a "Cloudflare Tunnel Testing" section.
- Document setup and run commands.
- Document `--origin-service URL` for developers who need to point the tunnel at a non-default local server.
- Document required Cloudflare prerequisite: the user must be logged in with access to the `neatlyhealth.app` zone.
- Document that the server remains read-only by default unless the existing `CRISP_ALLOW_WRITES` and `CRISP_ALLOW_DESTRUCTIVE` env vars are intentionally set.
- Add a remote MCP client example using `https://crisp-mcp-dev.neatlyhealth.app/mcp`.
- Add troubleshooting notes for missing `cert.pem`, existing DNS record conflicts, port `8300` conflicts, wrong `--origin-service` values, and Cloudflare `1016` errors when DNS points to a non-running tunnel.

Automated verification:

- `uv run pytest`
- `uv run ruff check .`
- `scripts/crisp-mcp-tunnel.sh dry-run`
- `scripts/crisp-mcp-tunnel.sh dry-run --origin-service http://127.0.0.1:8123`

Manual verification:

- Follow the README instructions from a clean shell and confirm the tunnel can be started without reading the script source.

## Testing Strategy

Automated tests should avoid requiring real Cloudflare account access by default.

- Unit-style script tests should exercise `help`, `dry-run`, and `dry-run --origin-service http://127.0.0.1:8123`.
- Mocked command-path tests can place fake `cloudflared` and `uv` binaries earlier in `PATH` and assert the script invokes the expected commands for `setup` and `run`.
- Syntax validation should use `bash -n`.
- Existing MCP verification should continue to use `uv run fastmcp list src/crisp_mcp/server.py --json --resources`.
- Full live tunnel setup should be treated as manual or opt-in because it mutates Cloudflare account state.

## External References

- Cloudflare Tunnel setup: https://developers.cloudflare.com/tunnel/setup/
- Cloudflare Tunnel routing: https://developers.cloudflare.com/tunnel/routing/
- Cloudflare locally-managed tunnel creation: https://developers.cloudflare.com/tunnel/advanced/local-management/create-local-tunnel/
- Cloudflare ingress configuration file: https://developers.cloudflare.com/tunnel/advanced/local-management/configuration-file/
