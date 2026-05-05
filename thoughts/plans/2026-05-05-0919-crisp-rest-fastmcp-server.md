# Crisp REST FastMCP Server Implementation Plan

date: 2026-05-05 09:19 PDT
git_commit: unavailable (repository has no HEAD commit)
branch: trunk
repository: crisp-mcp
research: thoughts/research/2026-05-05-0904-crisp-chat-mcp-server.md
topic: crisp-rest-fastmcp-server
tags: [plan, mcp, fastmcp, crisp, rest, website-token]
status: implemented-optional-live-pending

## Overview

Build a Python FastMCP server that exposes the Crisp REST API through direct HTTP calls to `https://api.crisp.chat/v1`.

The implementation must not use `python-crisp-api` / `crisp-api`. The server will use FastMCP for the MCP protocol surface and a small first-party REST client for Crisp authentication, request execution, response normalization, and error handling.

The planned scope is REST-only, Website Token-only, and single-workspace. "Fully featured" means every Crisp REST endpoint whose documented tier includes `website`, with user-only and plugin-only endpoints excluded unless the project later adds Plugin Token support.

## Current State Analysis

This repository is a fresh package scaffold:

- `README.md` is empty.
- `.python-version` pins local Python to `3.11`.
- `pyproject.toml` declares package `crisp-mcp`, Python `>=3.11`, no runtime dependencies, and a `crisp-mcp = "crisp_mcp:main"` console script.
- `src/crisp_mcp/__init__.py` contains the whole runtime surface and only prints `Hello from crisp-mcp!`.
- There are no tests, no lockfile, no FastMCP server object, no HTTP client, no configuration layer, and no Crisp credentials handling.
- `thoughts/research/2026-05-05-0904-crisp-chat-mcp-server.md` already establishes that Crisp's current REST reference is broader than the Python wrapper and that Website Token auth is the expected project scope.

External facts checked during planning:

- FastMCP v3 docs define `FastMCP` as the central container for tools, resources, and prompts, and support server startup via Python files, explicit instances, or factory functions.
- FastMCP docs recommend exact version pins for production because minor versions may include breaking changes.
- FastMCP tool annotations support `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint`; these are advisory, so code-level gates are still required.
- Crisp's REST reference was updated on March 18, 2026 and states likely high-use resources are marked with a star.
- Crisp Website Token auth requires HTTP Basic auth plus `X-Crisp-Tier: website`; Website Tokens are single-workspace and limited to 10,000 requests/day.
- Crisp API library docs say the baseline always-up-to-date libraries are Go and Node; the Python wrapper is listed but not described as a baseline library. Direct REST calls are therefore the right implementation path for this Python project.

## Desired End State

The repository contains a working MCP server with:

- A FastMCP app factory that can be imported by the FastMCP CLI and run through the `crisp-mcp` console script.
- Direct Crisp REST execution using `httpx`, Website Token credentials, `X-Crisp-Tier: website`, clear timeouts, and token-safe error messages.
- A local endpoint catalog for Website Token-compatible Crisp REST operations.
- A small MCP tool surface that exposes the catalog without registering hundreds of high-token individual tools:
  - read-only catalog discovery tools/resources
  - a read-only operation caller for `GET` and `HEAD`
  - a non-destructive mutation caller for safe `POST`, `PUT`, and `PATCH`
  - a separately gated destructive caller for `DELETE` and high-impact operations such as purge, unsubscribe, key roll, remove, delete, abort, and irreversible dispatch-like actions
- FastMCP annotations and tags that accurately communicate read-only, write, and destructive behavior.
- Automated tests for config loading, auth headers, REST response/error handling, endpoint safety classification, tool registration, and mocked tool calls.
- Documentation for local setup, MCP client configuration, credentials, safety gates, and live read-only smoke testing.

## What We're NOT Doing

- Not using `python-crisp-api` / `crisp-api`.
- Not implementing Crisp RTM, webhooks, Chatbox SDKs, Workflow API, or Crisp's beta MCP API.
- Not supporting Plugin Token or multi-workspace Marketplace integrations in this first server.
- Not exposing user-only or plugin-only REST endpoints under Website Token auth.
- Not persisting Crisp token credentials to disk.
- Not enabling destructive live operations by default.
- Not requiring manual verification except where real Crisp credentials or workspace judgment are needed.

## Design Options Considered

### Option 1: Use `python-crisp-api`

Rejected. This conflicts with the user requirement and the local research finding that the Python wrapper does not cover the current 2026 REST surface.

### Option 2: One Raw `crisp_request` Proxy Tool

This would be the fastest way to reach broad REST coverage. It has poor MCP ergonomics, weak discoverability, and a high safety risk because every method/path/body combination would be accepted unless substantial validation was added.

### Option 3: Endpoint Catalog Plus Categorized Dispatch Tools

Recommended. Keep the MCP surface compact while still constraining calls to known Crisp operations. The catalog provides operation IDs, method/path templates, tier eligibility, required path parameters, query/body metadata where available, and safety classification. Separate dispatch tools enforce read/write/destructive boundaries in code.

This approach is more work than a raw proxy, but it gives a complete REST-oriented server without depending on the incomplete Python SDK or creating hundreds of individual MCP tools.

## Implementation Approach

Use a factory-oriented package structure:

- `src/crisp_mcp/__init__.py` - package exports and backward-compatible `main()` import.
- `src/crisp_mcp/__main__.py` - `python -m crisp_mcp` entry point.
- `src/crisp_mcp/cli.py` - argument parsing and server startup.
- `src/crisp_mcp/config.py` - environment and CLI configuration.
- `src/crisp_mcp/errors.py` - `CrispMCPError`, `CrispAPIError`, and safe error formatting.
- `src/crisp_mcp/rest.py` - async direct REST client backed by `httpx`.
- `src/crisp_mcp/catalog.py` - endpoint descriptors, lookup helpers, filters, and safety classification.
- `src/crisp_mcp/tools.py` - FastMCP tool/resource registration helpers.
- `src/crisp_mcp/server.py` - `create_server()` and module-level `mcp` for FastMCP CLI discovery.
- `tests/` - focused pytest suite.

Dependencies:

- Add an exact FastMCP v3 pin in `pyproject.toml` after checking the latest release at implementation time.
- Add `httpx` for direct REST calls.
- Add dev dependencies for `pytest`, `pytest-httpx` or `respx`, and `ruff`.
- Generate and commit `uv.lock` after dependency resolution.

Configuration contract:

- `CRISP_TOKEN_ID` - Website Token identifier.
- `CRISP_TOKEN_KEY` - Website Token secret key.
- `CRISP_WEBSITE_ID` - default workspace identifier.
- `CRISP_API_BASE_URL` - optional, defaults to `https://api.crisp.chat/v1`.
- `CRISP_TIMEOUT_SECONDS` - optional, defaults to a conservative HTTP timeout such as 10 seconds.
- `CRISP_ALLOW_WRITES` - optional, defaults to false if the project wants read-only-by-default runtime mode.
- `CRISP_ALLOW_DESTRUCTIVE` - optional, defaults to false and must be true for destructive operation execution.

## Phase 1: Project Foundation And Server Skeleton

Overview: Convert the greeting scaffold into an importable FastMCP server package without making live Crisp calls.

Files:

- `pyproject.toml`
- `src/crisp_mcp/__init__.py`
- `src/crisp_mcp/__main__.py`
- `src/crisp_mcp/cli.py`
- `src/crisp_mcp/config.py`
- `src/crisp_mcp/server.py`
- `tests/test_config.py`
- `tests/test_server_registration.py`

Required changes:

- Add runtime and dev dependencies.
- Move the console script target to `crisp_mcp.cli:main` or keep `crisp_mcp:main` as a thin wrapper around `cli.main`.
- Implement config loading that does not require credentials merely to list tools.
- Implement `create_server(config: CrispConfig | None = None) -> FastMCP`.
- Expose a module-level `mcp = create_server()` for FastMCP CLI discovery.
- Add placeholder metadata tools/resources that can be listed without credentials.

Automated verification:

- `uv sync`
- `uv run pytest tests/test_config.py tests/test_server_registration.py`
- `uv run python -m crisp_mcp --version`
- `uv run fastmcp list src/crisp_mcp/server.py --json --resources`

Manual verification:

- None.

Progress:

- [x] Added runtime and dev dependencies and refreshed `uv.lock`.
- [x] Implemented lazy configuration loading, CLI startup, and FastMCP server factory.
- [x] Added placeholder metadata tools/resources that list without credentials.
- [x] Automated verification passed: `uv sync`.
- [x] Automated verification passed: `uv run pytest tests/test_config.py tests/test_server_registration.py`.
- [x] Automated verification passed: `uv run python -m crisp_mcp --version`.
- [x] Automated verification passed: `uv run fastmcp list src/crisp_mcp/server.py --json --resources`.

## Phase 2: Direct Crisp REST Client

Overview: Implement the direct HTTP layer that replaces the incomplete Python SDK.

Files:

- `src/crisp_mcp/rest.py`
- `src/crisp_mcp/errors.py`
- `src/crisp_mcp/config.py`
- `tests/test_rest_client.py`
- `tests/test_errors.py`

Required changes:

- Implement `CrispRestClient` with async request support.
- Use `httpx.AsyncClient` with Basic auth from `CRISP_TOKEN_ID` / `CRISP_TOKEN_KEY`.
- Always send `X-Crisp-Tier: website`.
- Support `GET`, `HEAD`, `POST`, `PUT`, `PATCH`, and `DELETE`.
- Build URLs from registered path templates and path parameters with safe encoding.
- Preserve query parameters and JSON request bodies without ad hoc string concatenation.
- Normalize successful Crisp responses by returning `data` when present and preserving useful response metadata.
- Handle empty-body responses and `HEAD` responses.
- Convert HTTP and Crisp error payloads into `CrispAPIError` with status, reason, and safe details.
- Ensure errors never include token identifiers, token keys, Basic auth values, or full request headers.

Automated verification:

- `uv run pytest tests/test_rest_client.py tests/test_errors.py`
- Mocked assertions that outgoing requests include `Authorization: Basic ...` and `X-Crisp-Tier: website`.
- Mocked assertions for 200, 202, 204, 206, 4xx, 5xx, malformed JSON, timeout, and connection-error behavior.

Manual verification:

- None.

Progress:

- [x] Implemented async direct REST client with Basic auth and `X-Crisp-Tier: website`.
- [x] Implemented safe path interpolation, query/body handling, response normalization, and HTTP/transport error conversion.
- [x] Implemented token-safe error formatting for API and local MCP errors.
- [x] Automated verification passed: `uv run pytest tests/test_rest_client.py tests/test_errors.py`.

## Phase 3: Endpoint Catalog And Safety Model

Overview: Define the Website Token-compatible REST operation catalog and classify operations before exposing execution tools.

Files:

- `src/crisp_mcp/catalog.py`
- `tests/test_catalog.py`
- `tests/fixtures/catalog_cases.py` or `tests/fixtures/catalog_cases.json`
- `README.md`

Required changes:

- Add an `Endpoint` descriptor with at least:
  - `operation_id`
  - `summary`
  - `method`
  - `path_template`
  - `tiers`
  - `scopes`
  - `path_parameters`
  - `query_parameters`
  - `body_kind`
  - `safety`
  - `tags`
  - `source_url`
- Populate the catalog from the current Crisp REST reference for endpoints whose tiers include `website`.
- Exclude user-only and plugin-only endpoints.
- Use operation IDs that are stable, readable, and grouped, for example `website.get`, `conversation.list`, `conversation.messages.send`, `people.profile.get`.
- Classify operations as:
  - `read` for `GET` and `HEAD`.
  - `write` for routine non-destructive mutations.
  - `destructive` for `DELETE` and high-impact mutations such as purge, unsubscribe, block/remove, key roll, scheduled deletion, abort, or irreversible dispatch.
- Add catalog filters for method, tag, safety, and starred/high-use operations.
- Add a validation helper that rejects unknown operation IDs, tier-incompatible operations, missing path parameters, unsafe paths, and calls through the wrong safety category.
- Document the catalog-source date and endpoint coverage assumptions in `README.md`.

Automated verification:

- `uv run pytest tests/test_catalog.py`
- Assert operation IDs are unique.
- Assert every catalog entry has a non-empty method, path template, source URL, and safety classification.
- Assert no catalog entry is plugin-only or user-only.
- Assert all `DELETE` operations and configured high-impact verbs are classified as `destructive`.
- Assert path interpolation rejects unknown or missing parameters.

Manual verification:

- None.

Progress:

- [x] Added endpoint descriptors and a Website Token-compatible catalog with 152 operations from the March 18, 2026 Crisp REST reference.
- [x] Added catalog filters, lookup helpers, safety classification, and validation helpers.
- [x] Documented catalog source date and Website Token coverage assumptions in `README.md`.
- [x] Automated verification passed: `uv run pytest tests/test_catalog.py`.

## Phase 4: FastMCP Tools And Resources

Overview: Register the MCP-facing surface and wire it to the catalog plus REST client.

Files:

- `src/crisp_mcp/tools.py`
- `src/crisp_mcp/server.py`
- `src/crisp_mcp/rest.py`
- `tests/test_tools.py`
- `tests/test_mcp_listing.py`

Required changes:

- Register read-only catalog tools:
  - `crisp_list_operations`
  - `crisp_get_operation`
- Register read-only execution tool:
  - `crisp_call_read_operation(operation_id, path_params, query=None)`
- Register non-destructive mutation tool:
  - `crisp_call_write_operation(operation_id, path_params, query=None, body=None)`
- Register destructive mutation tool:
  - `crisp_call_destructive_operation(operation_id, path_params, query=None, body=None, confirm_destructive=False)`
- Register operation metadata resources:
  - `crisp://operations`
  - `crisp://operations/{operation_id}`
- Mark read-only tools/resources with `readOnlyHint: true`.
- Mark write tools with `readOnlyHint: false`, `destructiveHint: false`, and `openWorldHint: true`.
- Mark destructive tools with `readOnlyHint: false`, `destructiveHint: true`, and `openWorldHint: true`.
- Add tool tags such as `catalog`, `read`, `write`, and `destructive`.
- Enforce runtime gates:
  - read calls can only execute catalog entries with `safety == "read"`.
  - write calls can only execute `safety == "write"` and require writes to be enabled if read-only-by-default mode is enabled.
  - destructive calls can only execute `safety == "destructive"`, require `CRISP_ALLOW_DESTRUCTIVE=true`, and require `confirm_destructive=True`.
- Keep credentials lazy so listing tools does not require a configured Crisp token.

Automated verification:

- `uv run pytest tests/test_tools.py tests/test_mcp_listing.py`
- `uv run fastmcp list src/crisp_mcp/server.py --json --resources`
- Mocked tool-call tests for read, write, and destructive paths.
- Assert destructive calls fail without both environment opt-in and explicit confirmation.
- Assert read-only calls cannot invoke write or destructive operations.

Manual verification:

- None.

Progress:

- [x] Registered catalog tools `crisp_list_operations` and `crisp_get_operation`.
- [x] Registered read, write, and destructive operation dispatch tools with FastMCP annotations and tags.
- [x] Registered operation metadata resources and resource template.
- [x] Enforced read/write/destructive safety categories and runtime gates in code.
- [x] Automated verification passed: `uv run pytest tests/test_tools.py tests/test_mcp_listing.py`.
- [x] Automated verification passed: `uv run fastmcp list src/crisp_mcp/server.py --json --resources`.

## Phase 5: Documentation And Developer Workflow

Overview: Make the server usable by another engineer or MCP client without reading implementation internals.

Files:

- `README.md`
- `pyproject.toml`
- `uv.lock`
- optional `mcp.json.example`

Required changes:

- Document setup with `uv sync`.
- Document required environment variables and credential safety.
- Document Website Token generation at a high level without storing secrets.
- Document supported scope: REST-only, Website Token-only, single workspace.
- Document operation discovery and examples using `fastmcp list` and `fastmcp call`.
- Document the safety split between read, write, and destructive tools.
- Document how to run read-only live smoke tests when credentials are available.
- Add project lint/test commands to README.

Automated verification:

- `uv run ruff check .`
- `uv run pytest`
- `uv run python -m crisp_mcp --version`
- `uv run fastmcp list src/crisp_mcp/server.py --json --resources`

Manual verification:

- None.

Progress:

- [x] Expanded `README.md` with setup, credentials, scope, operation discovery, call examples, safety gates, and developer commands.
- [x] Added `mcp.json.example` for stdio MCP client configuration.
- [x] Updated project metadata description.
- [x] Automated verification passed: `uv run ruff check .`.
- [x] Automated verification passed: `uv run pytest`.
- [x] Automated verification passed: `uv run python -m crisp_mcp --version`.
- [x] Automated verification passed: `uv run fastmcp list src/crisp_mcp/server.py --json --resources`.

## Phase 6: Optional Credentialed Live Smoke Verification

Overview: Verify the server against a real Crisp workspace only when the user provides credentials.

Files:

- `tests/test_live_read_only.py` or `scripts/smoke_read_only.py`
- `README.md`

Required changes:

- Add a live read-only smoke command that is skipped unless all required env vars are present.
- Use a harmless Website Token-compatible read endpoint, preferably current website details or another read-only operation.
- Ensure the smoke command prints no token values.
- Do not include live write or destructive smoke tests in default verification.

Automated verification:

- Without credentials: `uv run pytest` should pass with live tests skipped.
- With credentials: `uv run pytest tests/test_live_read_only.py -m live` or `uv run python scripts/smoke_read_only.py` should perform one read-only request and return structured success.

Manual verification:

- User input required only if live verification is desired:
  - Provide `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, and `CRISP_WEBSITE_ID` in the shell environment.
  - Confirm that running the documented live read-only smoke command against the intended workspace is acceptable.

Progress:

- [x] Added `tests/test_live_read_only.py` gated by `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, and `CRISP_WEBSITE_ID`.
- [x] Documented the live read-only smoke command in `README.md`.
- [x] Automated verification passed without credentials: `uv run pytest tests/test_live_read_only.py -m live` skipped the live request.
- [x] Automated verification passed without credentials: `uv run pytest` reported 27 passed, 1 skipped.
- [ ] Optional manual verification: run the live read-only smoke test against a real Crisp workspace after credentials and workspace intent are confirmed.

## Testing Strategy

Use automated tests as the default source of confidence:

- Unit tests for configuration defaults, missing credentials, and secret masking.
- HTTP-client tests with mocked Crisp responses.
- Catalog tests for uniqueness, tier compatibility, path interpolation, and safety classification.
- Tool tests that call handlers with a mocked REST client.
- FastMCP listing tests to catch registration and schema regressions.
- CLI tests for version/help/import behavior.
- Optional live read-only smoke test gated by environment variables.

Manual verification should be limited to credentialed live testing because that is the only part requiring user-provided secrets and workspace intent.

## Scope Boundaries And Follow-Up Decisions

Assumptions encoded in this plan:

- Website Token-compatible means any endpoint whose documented tier list includes `website`.
- One MCP server is enough; destructive behavior is separated by tool name, tag, annotation, environment gate, and explicit confirmation argument.
- FastMCP remains the framework, but the Crisp REST client is first-party code in this repository.

Future follow-ups if scope changes:

- Add Plugin Token support and plugin-only endpoints as a separate auth mode.
- Add higher-level typed convenience tools for the most common starred endpoints after the catalog dispatcher is stable.
- Add generated schema extraction from Crisp's Postman collection if catalog maintenance becomes too manual.

## External References

- FastMCP server docs: https://gofastmcp.com/servers/server
- FastMCP installation and version pinning guidance: https://gofastmcp.com/getting-started/installation
- FastMCP tool annotations and visibility: https://gofastmcp.com/servers/tools
- FastMCP CLI listing/calling docs: https://gofastmcp.com/cli/client
- Crisp REST API Reference V1: https://docs.crisp.chat/references/rest-api/v1/
- Crisp REST authentication overview: https://docs.crisp.chat/guides/rest-api/authentication/
- Crisp Website Token authentication: https://docs.crisp.chat/guides/rest-api/authentication/website-token/
- Crisp REST API libraries: https://docs.crisp.chat/guides/rest-api/api-libraries/
