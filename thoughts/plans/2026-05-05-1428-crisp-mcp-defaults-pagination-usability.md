# Crisp MCP Defaults And Pagination Usability Implementation Plan

date: 2026-05-05 14:28 PDT
git_commit: 84e8aea
branch: trunk
repository: crisp-mcp
topic: crisp-mcp-defaults-pagination-usability
tags: [plan, mcp, crisp, usability, defaults, pagination]
status: complete

## Overview

Fix the MCP surface so the configured Crisp website is treated as mandatory server-owned state, and so invalid Crisp pagination values are caught locally before they become opaque Crisp API errors.

The current implementation allows the MCP server to start without Crisp credentials or `CRISP_WEBSITE_ID`. That is the core design defect. A Crisp MCP instance is a single-workspace server and must not start unless `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, and `CRISP_WEBSITE_ID` are present and non-empty.

The server also has a configured `website_id` injection path, but the operation catalog still presents `website_id` as a normal client path parameter. That trains MCP clients and agents to look for it, even though it must be provided by the MCP instance. The generic REST operation runner also forwards query parameters without local validation, which lets `per_page=5` reach Crisp and fail with `416 underflow_page_size`.

This plan keeps the REST catalog architecture, but makes it safer and easier to use:

- make `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, and `CRISP_WEBSITE_ID` hard startup requirements;
- make server-owned `website_id` visible in MCP metadata without exposing the actual ID;
- make client-required path parameters exclude server-owned values;
- reject any client-supplied `website_id`;
- validate and normalize known query parameters, starting with `per_page`;
- keep the fix focused on the generic MCP operation surface.

## Current State Analysis

- `CrispConfig.website_id` is loaded from `CRISP_WEBSITE_ID` in `src/crisp_mcp/config.py:62`.
- `load_config()` chooses `.env.<environment>` based on `CRISP_ENV`, defaulting to local, in `src/crisp_mcp/config.py:56`.
- `CrispConfig` currently allows `token_id=None`, `token_key=None`, and `website_id=None` in `src/crisp_mcp/config.py:33`.
- `create_server()` currently accepts `config=None` and falls back to `load_config()` in `src/crisp_mcp/server.py:61`, but `load_config()` does not fail when required Crisp env vars are missing.
- `src/crisp_mcp/server.py:77` creates the exported FastMCP instance with `mcp = create_server()`, which means unconfigured import/listing currently succeeds instead of failing closed.
- `tests/test_server_registration.py:12` explicitly verifies placeholder server creation without credentials; that test encodes the wrong runtime contract and must be removed or inverted.
- `tests/test_mcp_listing.py:7` verifies tool/resource listing without credentials; that test also conflicts with the hard requirement that MCP startup needs configured Crisp env vars.
- `crisp_call_read_operation`, `crisp_call_write_operation`, and `crisp_call_destructive_operation` all call `_with_default_website_id()` before validation in `src/crisp_mcp/tools.py:94`, `src/crisp_mcp/tools.py:121`, and `src/crisp_mcp/tools.py:161`.
- `_with_default_website_id()` injects `config.website_id` only when the caller omitted `website_id` in `src/crisp_mcp/tools.py:223`.
- `tests/test_tools.py:66` verifies that read operations use the configured default website ID when no `path_params` are provided.
- `crisp_server_info` reports `website_id_configured`, but not that `website_id` is a server-owned path parameter, in `src/crisp_mcp/tools.py:233`.
- `Endpoint.to_dict()` returns raw catalog metadata in `src/crisp_mcp/catalog.py:43`; it does not distinguish REST path parameters from client-required path parameters.
- `list.conversations` is cataloged with `path_parameters=("website_id", "page_number")` in `src/crisp_mcp/catalog.py:62`.
- `get.messages.in.conversation` is cataloged with `path_parameters=("website_id", "session_id")` in `src/crisp_mcp/catalog.py:208`.
- `validate_operation_call()` validates operation existence, safety, tier compatibility, and path interpolation only in `src/crisp_mcp/catalog.py:2106`.
- `CrispRestClient.request()` sends `_clean_query(query)` directly to `httpx` in `src/crisp_mcp/rest.py:48`; `_clean_query()` only removes `None` values in `src/crisp_mcp/rest.py:141`.
- The README documents the intended default behavior: if `{website_id}` is omitted, the server uses `CRISP_WEBSITE_ID` in `README.md:251`.
- The actual FastMCP input schema for `crisp_call_read_operation` requires only `operation_id`; `path_params` is optional. The usability problem is partly the operation metadata and generic workflow, but the deeper startup problem is that missing Crisp configuration is currently tolerated.
- The official Crisp REST API reference says `List Conversations` `per_page` is between `20` and `50`, defaulting to `20`. The same `20` to `50` range appears for `List People Profiles`.
- Live behavior confirmed the failure mode: `per_page=5` on `list.conversations` returned Crisp API `416 underflow_page_size`.

External reference:

- Crisp REST API Reference V1: https://docs.crisp.chat/references/rest-api/v1/

## Desired End State

- The MCP server fails before startup if any of these are missing or blank:
  - `CRISP_TOKEN_ID`
  - `CRISP_TOKEN_KEY`
  - `CRISP_WEBSITE_ID`
- There is no supported MCP runtime mode with an unconfigured website ID.
- Unit tests may still construct valid fake configs, but every server instance must have non-empty Crisp credentials and a non-empty website ID.
- MCP clients can discover that `website_id` is owned by the server and must be omitted from normal calls.
- `crisp_list_operations` and `crisp_get_operation` still expose raw REST path details, but also expose client-focused fields:
  - `server_defaulted_path_parameters`
  - `client_required_path_parameters`
  - `query_parameter_specs`
  - concise usage notes for server-owned path parameters
- For operations whose REST path contains `{website_id}`:
  - omitted `website_id` is always injected server-side from `CRISP_WEBSITE_ID`;
  - any caller-supplied `website_id`, matching or not, fails locally with a clear single-workspace/server-owned-parameter error.
- Known query constraints fail locally with clear MCP errors:
  - `list.conversations` `per_page` must be `20..50`;
  - `list.people.profiles` `per_page` must be `20..50`;
  - unknown query parameters are rejected before the HTTP request is sent.
- Documentation examples use server-owned `website_id` behavior and do not include `website_id` in normal `path_params`.

## What We're NOT Doing

- Not changing Crisp credentials, token tiers, or MCP auth behavior.
- Not exposing the configured website ID value in server metadata.
- Not removing the generic REST operation tools.
- Not generating one MCP tool for all 152 REST operations in this pass.
- Not adding a curated support-message helper.
- Not preserving unconfigured server startup.
- Not accepting client-supplied `website_id`.
- Not changing write or destructive operation gates.
- Not scraping Crisp docs at runtime.
- Not editing or reverting unrelated uncommitted files currently in the worktree.

## Design Options Considered

### Option 1: Required Config, Metadata, And Validation

Make Crisp credentials and `CRISP_WEBSITE_ID` mandatory at startup. Keep only the generic operation tools, then add client-focused metadata and local query validation.

Pros:

- Smallest code change.
- Directly fixes unconfigured MCP startup.
- Directly fixes the misleading `website_id` discovery issue.
- Directly fixes `per_page=5` by failing locally with a clear message.
- Preserves the current REST catalog model.

Cons:

- Clients still need to compose `list.conversations` plus `get.messages.in.conversation` for common support tasks.
- The generic `path_params` and `query` objects remain less ergonomic than typed MCP tools.

Recommended.

### Option 2: Generate Typed MCP Tools For Many Operations

Generate operation-specific MCP tools from the catalog, with typed path and query schemas for every endpoint.

Tracking issue: https://github.com/andrew-nguyen/crisp-mcp/issues/1

Pros:

- Best long-term MCP ergonomics.
- Each tool can expose narrow input schemas instead of generic `path_params` and `query` maps.

Cons:

- Large change across tool registration, tests, and generated metadata.
- Risks a noisy MCP surface with 152 operations.
- More than is needed to fix the current failure mode.
- Tracked separately; do not include in this implementation.

## Implementation Approach

Implement Option 1.

First make configuration validity a hard boundary. `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, and `CRISP_WEBSITE_ID` are required for the MCP server to start. Remove placeholder/no-credentials server startup from the runtime contract and invert tests that currently expect it.

Keep the generic operation runner, but add a client-facing metadata layer around catalog entries. Do not mutate the raw `Endpoint.path_parameters`; add derived fields that tell clients what they actually need to provide for this configured MCP instance.

Replace `_with_default_website_id()` with a stricter path-parameter resolver:

- copy caller `path_params`;
- because `config.website_id` is always configured for a server instance, when the endpoint path includes `website_id`:
  - inject it when omitted;
  - reject it when supplied by the client, regardless of value;
- remove the no-default fallback branch from MCP runtime behavior.

Add query validation between endpoint lookup and `_call_endpoint()`:

- reject unknown query parameters by comparing against `endpoint.query_parameters`;
- normalize known integer query parameters when supplied as numeric strings;
- validate `per_page` constraints for `list.conversations` and `list.people.profiles`;
- normalize known boolean-style Crisp parameters from Python booleans to `"1"` or `"0"` where specs are added;
- return the normalized query to the REST client.

## Phase 1: Hard Startup Config And Server-Owned Website ID

Overview: Make Crisp credentials and `CRISP_WEBSITE_ID` mandatory for every MCP server instance, then make server-owned website ID behavior discoverable and enforce the single-workspace boundary locally.

Files:

- `src/crisp_mcp/config.py`
- `src/crisp_mcp/server.py`
- `src/crisp_mcp/tools.py`
- `src/crisp_mcp/catalog.py`
- `tests/test_config.py`
- `tests/test_server_registration.py`
- `tests/test_tools.py`
- `tests/test_mcp_listing.py`
- `README.md`

Required changes:

- Change `CrispConfig` so `token_id`, `token_key`, and `website_id` are non-optional runtime fields, or add equivalent validation that rejects missing/blank values before any server instance is created.
- Add a single validation error that names all missing required variables instead of failing one variable at a time.
- Make `load_config()` fail when `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, or `CRISP_WEBSITE_ID` is missing or blank.
- Make `create_server()` require a valid `CrispConfig`. If it keeps accepting `config=None`, that path must call the hard-validating `load_config()` and fail closed.
- Remove or invert tests that expect placeholder tools/resources without credentials.
- Update all server/tool tests to use a valid fake `CrispConfig` with token ID, token key, and website ID.
- Keep pure catalog tests independent of Crisp credentials where they do not construct an MCP server.
- Add a helper such as `_operation_payload(config, endpoint)` that wraps `endpoint.to_dict()`.
- Add `server_defaulted_path_parameters` to operation payloads. Include `"website_id"` for every endpoint whose REST path uses it.
- Add `client_required_path_parameters` to operation payloads. This must be raw `endpoint.path_parameters` minus server-owned path parameters.
- Add a usage note such as: `website_id is owned by this MCP server; omit it from path_params`.
- Update `crisp_list_operations`, `crisp_get_operation`, `crisp://operations`, and `crisp://operations/{operation_id}` to use the wrapped payload.
- Replace `_with_default_website_id()` with `_resolve_path_params(config, endpoint, path_params)` or equivalent.
- Inject `config.website_id` for endpoint paths containing `{website_id}`.
- Reject any caller-supplied `website_id`, even if it matches the configured value.
- Remove the MCP runtime branch where `website_id` can be missing and supplied by the caller.
- Update README examples so normal calls pass only non-default path parameters, for example `{"operation_id":"list.conversations","path_params":{"page_number":"1"}}`.

Automated verification:

- `uv run pytest tests/test_config.py tests/test_server_registration.py`
- `uv run pytest tests/test_tools.py tests/test_mcp_listing.py`
- `uv run pytest tests/test_catalog.py`
- `CRISP_ENV=production uv run fastmcp list src/crisp_mcp/server.py --json --resources` or an equivalent command with `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, and `CRISP_WEBSITE_ID` set.
- Add tests that `load_config()` raises when any required Crisp env var is missing or blank.
- Add tests that server construction without required Crisp config fails before tool registration.
- Add tests that `crisp_get_operation("list.conversations")` reports `client_required_path_parameters == ["page_number"]` for a valid server config.
- Add tests that `crisp_get_operation("get.messages.in.conversation")` reports `client_required_path_parameters == ["session_id"]`.
- Add tests that any caller-supplied `website_id` fails before any HTTP request is made.

Manual verification:

- [x] In an MCP client, call `crisp_server_info` and confirm `website_id_configured` is true.
- [x] Call `crisp_get_operation` for `list.conversations` and confirm the client-facing required parameters do not include `website_id`.
- [x] Call `crisp_call_read_operation` for `list.conversations` with only `page_number` in `path_params` and confirm the call succeeds.
- [x] Attempt to start the MCP server without `CRISP_WEBSITE_ID` and confirm startup fails with a clear required-configuration error.

Progress:

- [x] Implemented hard startup validation for `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, and `CRISP_WEBSITE_ID`.
- [x] Implemented server-owned `website_id` operation metadata and local rejection for caller-supplied `website_id`.
- [x] Updated Phase 1 docs and tests for required config and server-owned `website_id` usage.
- [x] Automated verification: `uv run pytest tests/test_config.py tests/test_server_registration.py tests/test_tools.py tests/test_mcp_listing.py tests/test_catalog.py -q`.
- [x] Automated verification: FastMCP listing via `uv run fastmcp list --command 'env ... fastmcp run ...' --json --resources` with dummy required Crisp env vars.
- [x] Additional verification: `uv run pytest tests/test_auth.py -q`, `uv run pytest tests/test_live_read_only.py -q`, and `uv run ruff check src tests`.
- [x] Manual verification: `crisp_server_info` reported `website_id_configured=true` and `server_owned_path_parameters=["website_id"]`.
- [x] Manual verification: `crisp_get_operation("list.conversations")` reported `client_required_path_parameters=["page_number"]`.
- [x] Manual verification: live `crisp_call_read_operation("list.conversations", path_params={"page_number":"1"})` succeeded without client-supplied `website_id` and returned status `206`.
- [x] Manual verification: startup with blank `CRISP_WEBSITE_ID` failed with `Missing required Crisp configuration: CRISP_WEBSITE_ID`.

## Phase 2: Query Parameter Specs And Pagination Guardrails

Overview: Add local validation for query parameters that Crisp constrains, starting with the `per_page` underflow case.

Files:

- `src/crisp_mcp/catalog.py`
- `src/crisp_mcp/tools.py`
- `src/crisp_mcp/rest.py` if query cleaning needs to accept normalized mappings only
- `tests/test_catalog.py`
- `tests/test_tools.py`
- `README.md`

Required changes:

- Add a lightweight query-parameter spec model, likely in `catalog.py`, with fields such as:
  - `type`
  - `minimum`
  - `maximum`
  - `default`
  - `allowed_values`
  - `description`
- Add `per_page` specs:
  - `list.conversations`: integer, min `20`, max `50`, default `20`.
  - `list.people.profiles`: integer, min `20`, max `50`, default `20`.
- Add `query_parameter_specs` to operation payloads.
- Add `validate_operation_query(endpoint, query)` or equivalent.
- Reject unknown query parameters before sending the HTTP request.
- For known integer specs, accept `int` or digit-only strings, normalize consistently, and reject non-numeric strings.
- For out-of-range `per_page`, raise a local `CatalogError` or `CrispMCPError` with a message that names the operation, parameter, valid range, and supplied value.
- Keep `query=None` and omitted `per_page` as the preferred path for default Crisp page size.

Automated verification:

- `uv run pytest tests/test_catalog.py tests/test_tools.py`
- Add a regression test that `per_page=5` for `list.conversations` raises locally and makes zero HTTP requests.
- Add a test that `per_page=20` for `list.conversations` passes and is sent to the mocked Crisp URL.
- Add a test that `per_page=50` passes and `per_page=51` fails.
- Add equivalent tests for `list.people.profiles`.
- Add a test that an unknown query parameter is rejected locally.

Manual verification:

- [x] Call `crisp_call_read_operation` for `list.conversations` with `per_page=5` and confirm the MCP error is local and actionable.
- [x] Call it again without `per_page` and confirm Crisp returns the default page.
- [x] Call it with `per_page=20` and confirm Crisp accepts the request.

Progress:

- [x] Implemented query parameter specs for `list.conversations` and `list.people.profiles`.
- [x] Implemented local unknown-query rejection and integer `per_page` normalization/range validation.
- [x] Added `query_parameter_specs` to operation payloads.
- [x] Automated verification: `uv run pytest tests/test_catalog.py tests/test_tools.py`.
- [x] Additional verification: `uv run ruff check src tests`.
- [x] Manual verification: `per_page=5` returned local `ToolError` naming `20..50`; omitted `per_page` and `per_page=20` both returned status `206` with 20 items.

## Phase 3: Documentation And Live Smoke Coverage

Overview: Make the corrected usage obvious in docs and add a live smoke path that catches this class of usability regression.

Files:

- `README.md`
- `tests/test_live_read_only.py`
- optional `thoughts/research/` follow-up only if implementation discovers new Crisp API constraints

Required changes:

- Document that `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, and `CRISP_WEBSITE_ID` are mandatory for MCP startup.
- Remove wording that suggests the server can list tools or start without Crisp credentials.
- Update README operation examples to omit `website_id` because `CRISP_WEBSITE_ID` is required server configuration.
- Add a short "Required Website Configuration" section explaining that the MCP instance is single-workspace and `website_id` is server-owned.
- Add a "Pagination Constraints" section documenting `per_page=20..50` for conversation and people profile listing.
- Update live read-only tests to include:
  - `crisp_call_read_operation("list.conversations", path_params={"page_number":"1"})`;
  - no client-supplied `website_id`;
  - no underflowing `per_page`;
  - fetching messages from one returned conversation with only `session_id` in `path_params`.

Automated verification:

- `uv run pytest tests/test_live_read_only.py`
- `uv run pytest tests/test_tools.py tests/test_catalog.py tests/test_mcp_listing.py`
- `uv run ruff check src tests`
- `CRISP_ENV=production uv run fastmcp list src/crisp_mcp/server.py --json --resources` or equivalent with required Crisp env vars set.

Manual verification:

- [x] Use the actual MCP client against the configured instance to list conversations and fetch messages without providing `website_id`.
- [x] Confirm the client no longer needs any filesystem lookup for `CRISP_WEBSITE_ID`.
- [x] Confirm `per_page=5` no longer reaches Crisp and instead returns the local validation error.

Progress:

- [x] Updated documentation for mandatory Crisp config, server-owned `website_id`, normal calls without `website_id`, and pagination constraints.
- [x] Updated live read-only smoke coverage to list conversations with only `page_number`, then fetch messages with only `session_id`.
- [x] Automated verification: `uv run pytest tests/test_live_read_only.py -q` skipped cleanly without live config.
- [x] Automated verification: `CRISP_ENV=production CRISP_MCP_AUTH_MODE=off uv run pytest tests/test_live_read_only.py -q` passed against the configured workspace.
- [x] Automated verification: `uv run pytest tests/test_tools.py tests/test_catalog.py tests/test_mcp_listing.py`.
- [x] Automated verification: `uv run ruff check src tests`.
- [x] Automated verification: FastMCP listing smoke via `uv run fastmcp list --command 'env ... fastmcp run ...' --json --resources`.
- [x] Final minimum verification sweep: `uv run pytest tests/test_catalog.py tests/test_tools.py tests/test_mcp_listing.py tests/test_live_read_only.py tests/test_config.py tests/test_server_registration.py -q` passed with 54 passed, 1 skipped.
- [x] Manual verification: actual MCP client listed conversations and fetched messages without client-supplied `website_id`; `per_page=5` returned local validation before Crisp.

## Testing Strategy

Use focused unit tests for the two defects, plus one live read-only smoke path.

Unit-level coverage:

- required-config validation for `CRISP_TOKEN_ID`, `CRISP_TOKEN_KEY`, and `CRISP_WEBSITE_ID`;
- catalog payload derivation for server-owned website ID;
- path parameter resolution and caller-supplied website ID rejection;
- query parameter validation and normalization;
- per-page lower and upper bounds;
- unknown query parameter rejection.

Tool-level coverage:

- read operation succeeds with only non-default path parameters;
- read operation rejects any caller-supplied `website_id`;
- read operation rejects `per_page=5` locally;
- list-conversations and get-messages compose correctly through the existing generic read-operation tool.

Live smoke coverage:

- list conversations page `1` without `website_id`;
- fetch messages for the latest conversation without `website_id`;
- avoid printing secrets or unnecessary customer PII in test logs.

Minimum verification before merging:

- `uv run pytest tests/test_catalog.py tests/test_tools.py tests/test_mcp_listing.py tests/test_live_read_only.py`
- `uv run pytest tests/test_config.py tests/test_server_registration.py`
- `uv run ruff check src tests`
- `CRISP_ENV=production uv run fastmcp list src/crisp_mcp/server.py --json --resources` or equivalent with required Crisp env vars set.

Manual acceptance:

- A user can ask an MCP client to inspect recent support conversations and messages through the generic Crisp read operation without inspecting local `.env` files or manually discovering `CRISP_WEBSITE_ID`.
- The MCP server refuses to start when `CRISP_WEBSITE_ID` or Crisp token credentials are missing.
- A client that tries `per_page=5` gets an immediate local validation error that names the valid `20..50` range.
