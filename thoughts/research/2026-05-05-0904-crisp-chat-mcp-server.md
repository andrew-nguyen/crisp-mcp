# Research: Crisp.chat MCP Server

date: 2026-05-05 09:04 PDT
git_commit: unavailable (repository has no HEAD commit)
branch: trunk
repository: crisp-mcp
topic: crisp-chat-mcp-server
tags: [research, mcp, crisp, fastmcp, python]
status: updated-after-feedback

## Research Question

What exists in this repository today, and what upstream API/library facts are relevant to creating a fully featured MCP server for Crisp.chat using FastMCP and `python-crisp-api`?

## Summary

This repository is a fresh Python package scaffold. It has no MCP server implementation, no tests, no lockfile, no runtime dependencies, and its only console entry point prints a greeting.

The current Crisp REST API reference is substantially broader and newer than the Python wrapper metadata. Crisp's REST reference was updated on March 18, 2026, while `crisp-api` 1.1.19 on PyPI was released on November 6, 2023 and states that it implements the REST API reference revision from January 16, 2023. The Python wrapper exposes `website`, `plugin`, and `bucket` resource modules; the current REST reference also includes areas such as Helpdesk, Campaigns, Analytics, Inbox, Verify, Plan, and Media. The REST reference is the more complete source for a full 2026 REST-surface MCP server.

FastMCP is available as a Python package and is currently documented around v3. Its PyPI latest version at research time is 3.2.4, released April 14, 2026, with Python >=3.10 support. This repository's Python floor is >=3.11, which is compatible with that package requirement.

Annotated feedback resolved two scope facts for this research artifact: the server scope is REST API only, and runtime authentication is expected to use a Crisp Website Token rather than Plugin Token support. The feedback also clarified that destructive operations can be separated inside one MCP server rather than split into a second server.

## Detailed Findings

### Local Repository State

- `README.md` exists and is 0 bytes.
- `.python-version` pins local Python to `3.11`.
- `.gitignore` excludes Python generated files, build artifacts, wheels, egg-info, and `.venv`.
- `pyproject.toml` defines package name `crisp-mcp`, version `0.1.0`, Python `>=3.11`, an empty `dependencies = []`, and a console script named `crisp-mcp`.
- The build backend is `uv_build>=0.8.13,<0.9.0`.
- `src/crisp_mcp/__init__.py` defines `main()` and prints `Hello from crisp-mcp!`.
- Git state has no HEAD commit. Current branch is `trunk`; all scaffold files are untracked.

### Current Runtime Surface

The configured console script points to `crisp_mcp:main`. The package initializer currently contains the entire runtime behavior:

```python
def main() -> None:
    print("Hello from crisp-mcp!")
```

There is no current FastMCP import, no MCP server object, no registered tools/resources/prompts, and no Crisp client configuration in the local codebase.

### Crisp REST API Surface

The Crisp REST API reference states that it gives access and control over Crisp data such as conversations and contacts. The reference index lists these top-level areas:

- Website base operations.
- Website conversations and individual conversation operations.
- People profiles, people events, people data, and subscriptions.
- Visitors.
- Availability.
- Operators and operator membership.
- Helpdesk locales, articles, categories, sections, feedback, redirections, settings, and domains.
- Campaigns and campaign templates.
- Analytics.
- Batch operations.
- Inbox operations.
- Website settings.
- Verify settings and keys.
- Website Connect endpoints.
- Plugin subscriptions, settings, billing, payload forwarding, and event dispatch.
- Plugin Connect account/session/websites/endpoints.
- Plan subscriptions.
- Bucket URL generation.
- Media animation listing.

The reference marks likely high-use routes with a star symbol. Examples visible in the reference include `List Conversations`, `Create A New Conversation`, `Get A Conversation`, `Get Messages In Conversation`, `Send A Message In Conversation`, `Get/Update Conversation Metas`, `Assign Conversation Routing`, `List People Profiles`, and several Plugin Connect routes.

### Crisp REST Authentication

Crisp documents two REST authentication methods:

- Website Token: single-workspace use, generated from the Crisp app, documented at 10,000 requests/day.
- Plugin Token: production/multi-workspace use, generated through Crisp Marketplace, scope-aware, documented at 5,000 requests/day by default with configurable quota.

REST requests use an `identifier`/`key` token pair. Direct HTTP examples use Basic Authentication plus the `X-Crisp-Tier` header. The quickstart also states that every request must include authentication tokens and the token tier, and that unauthenticated requests return an `invalid_session` error. Submitted POST/PUT/PATCH data is schema-validated by the API, with invalid payloads returning `invalid_data`.

The annotated feedback sets this project's expected token tier to Website Token. In Crisp's authentication guide, Website Tokens are described for quick scripts and single-workspace integrations, with direct generation from the Crisp workspace and a documented quota of 10,000 requests/day.

### `python-crisp-api` Package Facts

PyPI lists `crisp-api` latest as version 1.1.19, released November 6, 2023. Its project description says it implements the Crisp REST API Reference V1 at revision `16/01/2023`.

The wrapper usage pattern is:

```python
from crisp_api import Crisp

client = Crisp()
client.set_tier("plugin")
client.authenticate(identifier, key)
```

The source creates a `Crisp` client with these resource attributes:

- `client.website`
- `client.plugin`
- `client.bucket`

The `Crisp` source uses:

- default REST host `https://api.crisp.chat`
- default base path `/v1`
- default timeout `5`
- HTTP Basic Auth when `identifier` and `key` are set
- `X-Crisp-Tier` through `set_tier()`
- JSON request bodies via `json.dumps(data)`
- `RouteError` for HTTP statuses >= 400
- return value `result["data"]` when present, otherwise `{}`

The wrapper's `website.py` exposes website, conversations, conversation messages, routing, metas, pages/events/files, state, block/transcript, people, settings, visitors, operators, availability, and batch methods. `plugin.py` exposes plugin subscription and plugin connect methods. `bucket.py` exposes bucket URL generation.

### REST API vs `python-crisp-api` Coverage Delta

The current Python wrapper resource module layout covers a subset of the 2026 REST reference surface. The wrapper has explicit modules for Website, Plugin, and Bucket resources. The 2026 REST reference additionally lists categories that do not appear as separate Python wrapper modules in the inspected source, including Helpdesk, Campaigns, Analytics, Inbox, Verify, Plan, and Media.

The REST API reference is therefore more complete than `python-crisp-api` for the current Crisp REST surface. Using only the wrapper's named resource methods would omit current REST sections and newer endpoint variants. Direct REST calls are required for any endpoint absent from the wrapper. The wrapper still documents useful client behavior for authentication headers, URL construction, default host/base path, timeout handling, and error conversion.

For Website Token and REST-only scope, the relevant delta is concentrated in website-owned REST areas. Current REST sections such as Helpdesk, Campaigns, Analytics, Inbox, Verify, and Media are listed in the REST reference but not present as first-class `python-crisp-api` resource modules in the inspected source. Plugin-only REST sections are less relevant to a Website Token-only server, but mixed-tier REST endpoints still need endpoint-level tier checks because the REST reference includes routes marked with tiers such as `user website plugin`, `user`, or `plugin`.

### Destructive Operation Meaning

In this research artifact, "destructive operations" means REST operations with high-impact state changes, especially `DELETE` endpoints and mutation endpoints that remove, unlink, unsubscribe, block, purge, batch-remove, schedule deletion, dispatch campaigns, roll keys, or otherwise make changes that are difficult to undo.

The annotated feedback clarifies that separation of destructive operations does not mean a second MCP server. The factual scope is one MCP server with destructive operations distinguishable from read-only and routine update operations in its exposed surface.

### FastMCP Facts

FastMCP's current PyPI page lists version 3.2.4, released April 14, 2026, with Python >=3.10. Its docs show the core pattern:

```python
from fastmcp import FastMCP

mcp = FastMCP("Demo")

@mcp.tool
def add(a: int, b: int) -> int:
    """Add two numbers"""
    return a + b

if __name__ == "__main__":
    mcp.run()
```

FastMCP server docs describe the `FastMCP` object as the central container for tools, resources, and prompts. Tools expose executable functions and infer schemas from type annotations and function signatures. Resources expose read-only data through URIs. FastMCP supports STDIO by default, HTTP using Streamable HTTP, and legacy SSE.

The docs also note that their published documentation reflects the `main` branch and may include features not yet released; PyPI is the release source checked for the current package version.

## Code References

- `pyproject.toml:1` - project metadata starts here.
- `pyproject.toml:9` - Python requirement is `>=3.11`.
- `pyproject.toml:10` - dependency list is empty.
- `pyproject.toml:12` - console script section.
- `pyproject.toml:13` - `crisp-mcp = "crisp_mcp:main"`.
- `pyproject.toml:15` - `uv_build` backend configuration.
- `src/crisp_mcp/__init__.py:1` - only package runtime function.
- `.python-version:1` - local Python version.
- `.gitignore:1` - generated Python/build ignores.

## External References

- Crisp REST API Reference V1: https://docs.crisp.chat/references/rest-api/v1/
- Crisp REST Quickstart: https://docs.crisp.chat/guides/rest-api/quickstart/
- Crisp REST Authentication: https://docs.crisp.chat/guides/rest-api/authentication/
- `python-crisp-api` GitHub repository: https://github.com/crisp-im/python-crisp-api
- `crisp-api` PyPI package: https://pypi.org/project/crisp-api/
- FastMCP docs: https://gofastmcp.com/
- FastMCP PyPI package: https://pypi.org/project/fastmcp/

## Open Questions

- Which 2026 REST endpoints marked only for `user` or `plugin` tiers are intentionally excluded from a Website Token-only server surface.
- Whether "fully featured" for Website Token scope includes every REST endpoint whose tier list includes `website`, or a curated subset of Website Token-compatible endpoints.
- What exact same-server convention identifies destructive operations: tool name prefix, tags/annotations, confirmation arguments, or another MCP-visible grouping.
