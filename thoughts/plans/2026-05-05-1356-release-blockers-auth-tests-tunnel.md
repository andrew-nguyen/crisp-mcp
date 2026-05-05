# Release Blockers Implementation Plan

date: 2026-05-05 13:56
git_commit: 84e8aead4d070e5cca9bc12ff568f708ee3dca19
branch: trunk
repository: /Users/avnguyen/neatly/projects/crisp-mcp
topic: Fix pre-release code review findings for HTTP auth enforcement, test isolation, and tunnel command accuracy
tags: [plan, release, mcp, auth, tests, tunnel]
status: implemented

## Overview

This plan fixes the three pre-release review findings:

1. HTTP MCP auth currently fails closed only through the CLI path, while direct FastMCP imports can still construct an unauthenticated HTTP app.
2. `CRISP_MCP_BEARER_TOKEN` is retained in config even when auth mode is `off`, which made `uv run pytest` fail in a developer shell with that token exported.
3. `scripts/crisp-mcp-tunnel.sh help` advertises a `status` command, but invoking it exits with "planned for a later implementation phase."

The release should not proceed until the first two items are fixed and verified. The tunnel command mismatch is smaller, but it should be cleaned up before release so the documented command surface is accurate.

## Current State Analysis

- [src/crisp_mcp/config.py](/Users/avnguyen/neatly/projects/crisp-mcp/src/crisp_mcp/config.py:85) has `validate_http_auth_policy(config, transport)`, which rejects `http`, `sse`, and `streamable-http` unless shared bearer auth is enabled or the explicit local bypass is set.
- [src/crisp_mcp/cli.py](/Users/avnguyen/neatly/projects/crisp-mcp/src/crisp_mcp/cli.py:61) calls `validate_http_auth_policy()` before `create_server(config).run(...)`, so the CLI fails closed for HTTP transports.
- [src/crisp_mcp/server.py](/Users/avnguyen/neatly/projects/crisp-mcp/src/crisp_mcp/server.py:10) creates and exports a plain `FastMCP` instance through `mcp = create_server()`. A direct FastMCP invocation can import this object and create/run an HTTP app without passing through the CLI policy check.
- Local FastMCP inspection shows `FastMCP.run(transport=...)`, `FastMCP.run_async(transport=...)`, and `FastMCP.http_app(transport=...)` are the relevant HTTP serving/app construction entry points. `http_app()` passes `self.auth` into the generated Starlette app, so an object with `auth=None` is unauthenticated unless policy rejects HTTP first.
- [src/crisp_mcp/config.py](/Users/avnguyen/neatly/projects/crisp-mcp/src/crisp_mcp/config.py:146) reads `CRISP_MCP_BEARER_TOKEN` regardless of `CRISP_MCP_AUTH_MODE`. With `CRISP_MCP_AUTH_MODE=off` and a token exported, `load_config().mcp_auth` differs from `MCPAuthConfig()`.
- [tests/test_config.py](/Users/avnguyen/neatly/projects/crisp-mcp/tests/test_config.py:41) expects environment config to equal a default `MCPAuthConfig`, but it does not clear `CRISP_MCP_BEARER_TOKEN`. The earlier review run failed for this reason.
- [scripts/crisp-mcp-tunnel.sh](/Users/avnguyen/neatly/projects/crisp-mcp/scripts/crisp-mcp-tunnel.sh:40) advertises `status`, but [scripts/crisp-mcp-tunnel.sh](/Users/avnguyen/neatly/projects/crisp-mcp/scripts/crisp-mcp-tunnel.sh:722) dispatches it to `not_implemented`.
- Existing automated coverage already verifies CLI HTTP rejection, shared bearer auth verifier behavior, ASGI auth behavior, write/destructive operation gates, and tunnel helper behavior.

## Desired End State

- Every supported HTTP MCP entry point fails closed unless local MCP auth is enabled or the explicit unauthenticated local bypass is configured.
- Direct server imports and FastMCP CLI usage cannot accidentally expose HTTP with `auth=None`.
- `CRISP_MCP_BEARER_TOKEN` is ignored when `CRISP_MCP_AUTH_MODE=off`, so inert bearer tokens do not leak into config objects or destabilize unrelated tests.
- The full test suite passes even when `CRISP_MCP_BEARER_TOKEN` is present in the outer shell.
- The tunnel helper help text and implemented commands match.
- Release verification is repeatable with lint, tests, MCP listing, CLI smoke, and package build.

## What We're NOT Doing

- Not changing Crisp REST operation catalog content or safety classifications.
- Not adding OAuth, Cloudflare Access, or a multi-user auth provider.
- Not changing stdio behavior; stdio should continue to work without MCP bearer auth.
- Not requiring live Crisp credentials for default automated verification.
- Not changing the Cloudflare tunnel setup semantics beyond fixing the advertised `status` mismatch.
- Not rotating or printing any bearer token or Crisp credential values.

## Implementation Approach

Recommended approach:

Introduce a small project-owned `FastMCP` subclass or wrapper in `src/crisp_mcp/server.py` that enforces `validate_http_auth_policy()` before HTTP transports are served or HTTP apps are constructed. Keep `create_server()` as the single construction path and keep `mcp = create_server()` available for FastMCP list/resource discovery.

Also update `_load_mcp_auth_config()` so the bearer token is only retained when `mode == "shared-bearer"`. This keeps off-mode config token-free and makes exported bearer tokens inert unless auth mode opts into using them.

For the tunnel helper, prefer removing the unimplemented `status` command from help and dispatch unless the release needs it. Implementing a full Cloudflare-aware status command is not necessary to address the release finding.

### Design Options

Option A: Enforce HTTP auth in the CLI only and document direct FastMCP usage as unsupported.

- Pros: Minimal code change.
- Cons: Leaves a real bypass for `mcp = create_server()` and FastMCP direct usage; not acceptable for release.
- Recommendation: Do not choose.

Option B: Enforce HTTP auth in a `FastMCP` subclass used by `create_server()`.

- Pros: Preserves current public construction API and FastMCP discovery, keeps `isinstance(server, FastMCP)` true, and covers `run`, `run_async`, and `http_app`.
- Cons: Adds a project-owned server class that needs focused tests.
- Recommendation: Choose this option.

Option C: Remove the exported `mcp` object and force all users through `python -m crisp_mcp`.

- Pros: Strongly funnels execution through the CLI.
- Cons: Breaks existing `fastmcp list src/crisp_mcp/server.py --json --resources` workflow documented in README and used by tests.
- Recommendation: Do not choose.

## Phase 1: Server-Level HTTP Auth Enforcement

### Overview

Move HTTP auth policy from a CLI-only guard to a server-object guard so direct FastMCP imports cannot serve unauthenticated HTTP by accident.

### Files

- `src/crisp_mcp/server.py`
- `tests/test_server_registration.py`
- `tests/test_auth.py` or a new focused server-policy test module
- `tests/test_cli.py`

### Required Changes

- [x] Add a `CrispFastMCP` class in `src/crisp_mcp/server.py` that subclasses `FastMCP`.
- [x] Store the resolved `CrispConfig` on the server object.
- [x] Override `run_async(self, transport=None, ...)` and call `validate_http_auth_policy(self._crisp_config, resolved_transport)` before delegating to `super().run_async(...)`.
- [x] Override `http_app(..., transport="http", ...)` and call `validate_http_auth_policy(self._crisp_config, transport)` before delegating to `super().http_app(...)`.
- [x] If `run()` does not dynamically route through the overridden `run_async()` in practice, override `run()` too and perform the same policy check before delegating. Local inspection indicates inherited `run()` calls `self.run_async(...)`, but an explicit override is acceptable for clarity if tests cover it.
- [x] Ensure `create_server()` instantiates `CrispFastMCP("Crisp REST API", auth=auth)` and then registers tools as it does today.
- [x] Keep `mcp = create_server()` intact so tool/resource listing still works without credentials.
- [x] Keep CLI validation in `cli.py` for user-friendly error messages before server construction/running; server-level enforcement is defense in depth, not a replacement for CLI validation.

### Automated Verification

- [x] Add a test that `create_server(CrispConfig(mcp_auth=MCPAuthConfig(mode="off"))).http_app(transport="streamable-http")` raises a `ValueError` mentioning shared bearer auth.
- [x] Add equivalent tests for `transport="http"` and `transport="sse"` unless this becomes redundant through parametrization.
- [x] Add a test that `http_app(transport="streamable-http")` succeeds when `MCPAuthConfig(mode="shared-bearer", bearer_token="test-token")` is configured.
- [x] Add a test that `http_app(transport="streamable-http")` succeeds when `allow_unauthenticated_http=True` is explicitly configured.
- [x] Add an async test for `run_async("streamable-http")` with auth mode off. Patch `FastMCP.run_http_async` or the subclass delegate so the test verifies policy rejection before a listening server starts.
- [x] Confirm existing CLI tests still pass.
- [x] Run `uv run pytest tests/test_auth.py tests/test_server_registration.py tests/test_cli.py -q`.

### Manual Verification

- [x] Run `CRISP_MCP_AUTH_MODE=off uv run python -m crisp_mcp --transport streamable-http --host 127.0.0.1 --port 8300 --path /mcp` and confirm it exits with the expected auth error.
- [x] Run direct FastMCP HTTP serving manually, if supported by the installed FastMCP CLI, and confirm it rejects unauthenticated HTTP before binding a port.
- [x] Run `uv run fastmcp list src/crisp_mcp/server.py --json --resources` and confirm listing still works without Crisp credentials.

## Phase 2: Bearer Token Config Semantics and Test Isolation

### Overview

Make bearer tokens active only when shared bearer auth mode is enabled, and add regression coverage so exported developer tokens cannot break unrelated config tests.

### Files

- `src/crisp_mcp/config.py`
- `tests/test_config.py`
- `tests/test_server_registration.py` if server auth assertions need adjustment

### Required Changes

- [x] In `_load_mcp_auth_config()`, parse `mode` first as it already does.
- [x] Only read/retain `CRISP_MCP_BEARER_TOKEN` when `mode == "shared-bearer"`.
- [x] Preserve the existing validation that `shared-bearer` mode requires a non-empty token.
- [x] Return `MCPAuthConfig(mode="off", bearer_token=None, ...)` even if `CRISP_MCP_BEARER_TOKEN` exists in the environment while auth mode is off.
- [x] Keep `CRISP_MCP_AUTH_CLIENT_ID` behavior unchanged unless a test shows it also contaminates off-mode equality. If strict off-mode cleanliness is preferred, document and test that off mode also uses the default client ID.
- [x] Add a regression test named along the lines of `test_load_config_ignores_bearer_token_when_auth_mode_off`.
- [x] Harden `test_load_config_reads_environment` by either explicitly clearing MCP auth variables or relying on the new semantics. Prefer both: clear unrelated auth env vars in the test and keep the explicit off-mode regression test.

### Automated Verification

- [x] Run `CRISP_MCP_BEARER_TOKEN=test-token uv run pytest tests/test_config.py -q` and confirm it passes.
- [x] Run `CRISP_MCP_BEARER_TOKEN=test-token uv run pytest -q` and confirm the full suite passes, with live tests skipped if live env is absent.
- [x] Run `uv run pytest tests/test_auth.py tests/test_server_registration.py -q` to confirm shared bearer behavior is unaffected.

### Manual Verification

- [x] In a shell with `CRISP_MCP_BEARER_TOKEN` exported and `CRISP_MCP_AUTH_MODE` unset or `off`, run `uv run python -m crisp_mcp --version` and confirm it succeeds without printing token values.
- [x] Confirm `crisp_server_info` still reports booleans only and never exposes bearer token values.

## Phase 3: Tunnel Helper Command Surface Cleanup

### Overview

Fix the mismatch between tunnel helper help text and implemented behavior. The recommended release fix is to remove the advertised `status` command unless there is a concrete requirement to ship it now.

### Files

- `scripts/crisp-mcp-tunnel.sh`
- `tests/test_tunnel_script.py`
- `README.md` only if it mentions `status` outside help output examples

### Required Changes

- [x] Remove `status` from the usage command list.
- [x] Remove the `status)` dispatch branch.
- [x] Remove `not_implemented()` if it becomes unused.
- [x] Add or update tests to assert `scripts/crisp-mcp-tunnel.sh help` does not advertise `status`.
- [x] Keep `help`, `dry-run`, `setup`, `run`, `server`, and `tunnel` behavior unchanged.

Alternative if productively useful:

- Implement `status` as a no-side-effect command that prints the same resolved defaults and local auth/run preflight values as dry-run, then optionally attempts `cloudflared tunnel --origincert ... info/list` only when cloudflared and the origin cert are available.
- This is more work and should be chosen only if release users need status diagnostics now.

### Automated Verification

- [x] Run `uv run pytest tests/test_tunnel_script.py -q`.
- [x] Run `scripts/crisp-mcp-tunnel.sh help` and assert the output does not include `status` if removing the command.
- [x] Run `scripts/crisp-mcp-tunnel.sh status` and assert it exits as an unknown command if removing the command.
- [x] Run `scripts/crisp-mcp-tunnel.sh dry-run` in the existing fake-command test harness to ensure no regression in documented tunnel setup output.

### Manual Verification

- [x] Read the help output and confirm every advertised command is implemented.
- [x] Confirm README does not instruct users to run `status`.

## Phase 4: Release Verification

### Overview

Run the same release-oriented checks used in the review, plus explicit contamination checks for exported bearer tokens.

### Files

- No source files expected unless verification exposes a missed issue.

### Automated Verification

- [x] `uv run ruff check .`
- [x] `uv run pytest`
- [x] `CRISP_MCP_BEARER_TOKEN=test-token uv run pytest`
- [x] `uv run python -m crisp_mcp --version`
- [x] `uv run fastmcp list src/crisp_mcp/server.py --json --resources`
- [x] `CRISP_MCP_AUTH_MODE=shared-bearer CRISP_MCP_BEARER_TOKEN=test-token uv run fastmcp list src/crisp_mcp/server.py --json --resources`
- [x] `uv build`

If the sandbox blocks `uv` cache access, run the same commands with the existing `.venv` executables for local verification and rerun `uv build` with appropriate filesystem permission before release.

### Manual Verification

- [x] Confirm unauthenticated HTTP startup fails closed through the CLI.
- [x] Confirm direct FastMCP HTTP serving fails closed or cannot be used to serve HTTP without shared bearer auth.
- [x] If live tunnel verification is in scope, export `CRISP_MCP_LIVE_TUNNEL_URL` and `CRISP_MCP_BEARER_TOKEN`, then run `uv run pytest tests/test_live_tunnel_auth.py -m live`. Automated command completed with 2 skipped because live tunnel URL input is absent.
- [x] If live Crisp API verification is in scope, export intended workspace credentials, then run `uv run pytest tests/test_live_read_only.py -m live`. Automated command completed with 1 skipped because live Crisp credentials are absent.

## Testing Strategy

Automated tests should cover policy at the lowest practical boundary:

- Config tests verify token parsing semantics independently of server construction.
- Server tests verify HTTP app construction and run paths cannot bypass auth policy.
- Auth tests verify valid and invalid bearer tokens still behave correctly.
- CLI tests verify user-facing fail-closed behavior and error text.
- Tunnel script tests verify command help matches implemented commands.

Manual tests should focus on runtime behaviors that are hard to assert without opening ports or using external services:

- HTTP startup fail-closed behavior.
- Direct FastMCP serving fail-closed behavior.
- Optional live Cloudflare tunnel authentication.
- Optional live Crisp read-only API smoke.

## Acceptance Criteria

- Default `uv run pytest` passes in a normal developer shell.
- `CRISP_MCP_BEARER_TOKEN=test-token uv run pytest` also passes.
- HTTP transports fail closed when auth mode is off and the bypass is not explicitly enabled.
- HTTP transports still work with `CRISP_MCP_AUTH_MODE=shared-bearer` and a configured token.
- Stdio listing and tool/resource discovery still work without Crisp credentials.
- Tunnel helper help text no longer advertises unimplemented commands.
- `uv build` succeeds and leaves releasable artifacts in `dist/`.
