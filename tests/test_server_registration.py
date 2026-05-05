import json

import pytest
from fastmcp import FastMCP

import crisp_mcp.server as server_module
from crisp_mcp.auth import SharedBearerTokenVerifier
from crisp_mcp.config import CrispConfig, MCPAuthConfig
from crisp_mcp.server import create_server


def _configured(**overrides):
    values = {
        "token_id": "token-id",
        "token_key": "token-key",
        "website_id": "website-id",
    }
    values.update(overrides)
    return CrispConfig(**values)


@pytest.mark.asyncio
async def test_create_server_registers_tools_with_required_config():
    server = create_server(_configured())

    tools = await server.list_tools()
    by_name = {tool.name: tool for tool in tools}

    assert isinstance(server, FastMCP)
    assert {"crisp_server_info", "crisp_list_operations"} <= set(by_name)
    assert by_name["crisp_server_info"].annotations.readOnlyHint is True
    assert by_name["crisp_list_operations"].annotations.readOnlyHint is True


@pytest.mark.asyncio
async def test_create_server_registers_resources_with_required_config():
    server = create_server(_configured())

    resources = await server.list_resources()
    uris = {str(resource.uri) for resource in resources}

    assert {"crisp://server-info", "crisp://operations"} <= uris


@pytest.mark.asyncio
async def test_server_info_resource_masks_credentials():
    server = create_server(_configured())

    result = await server.read_resource("crisp://server-info")
    payload = json.loads(result.contents[0].content)

    assert payload["credentials_configured"] is True
    assert payload["website_id_configured"] is True
    assert payload["server_owned_path_parameters"] == ["website_id"]
    assert "token-id" not in result.contents[0].content
    assert "token-key" not in result.contents[0].content


def test_create_server_rejects_missing_required_config_before_tool_registration(
    monkeypatch,
):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("tools should not be registered")

    monkeypatch.setattr(server_module, "register_tools", fail_if_called)

    with pytest.raises(ValueError) as exc_info:
        create_server(CrispConfig(token_id=None, token_key="", website_id=" "))

    message = str(exc_info.value)
    assert "CRISP_TOKEN_ID" in message
    assert "CRISP_TOKEN_KEY" in message
    assert "CRISP_WEBSITE_ID" in message


def test_create_server_has_no_auth_provider_by_default():
    server = create_server(_configured())

    assert server.auth is None


def test_create_server_adds_auth_provider_for_shared_bearer_mode():
    server = create_server(
        _configured(
            mcp_auth=MCPAuthConfig(
                mode="shared-bearer",
                bearer_token="test-token",
            )
        )
    )

    assert isinstance(server.auth, SharedBearerTokenVerifier)


@pytest.mark.parametrize("transport", ["http", "sse", "streamable-http"])
def test_server_http_app_rejects_http_transports_without_auth(transport):
    server = create_server(_configured(mcp_auth=MCPAuthConfig(mode="off")))

    with pytest.raises(ValueError, match="CRISP_MCP_AUTH_MODE=shared-bearer"):
        server.http_app(transport=transport)


def test_server_http_app_allows_shared_bearer_auth():
    server = create_server(
        _configured(
            mcp_auth=MCPAuthConfig(
                mode="shared-bearer",
                bearer_token="test-token",
            )
        )
    )

    app = server.http_app(transport="streamable-http")

    assert app is not None


def test_server_http_app_allows_explicit_local_http_bypass():
    server = create_server(
        _configured(
            mcp_auth=MCPAuthConfig(
                mode="off",
                allow_unauthenticated_http=True,
            )
        )
    )

    app = server.http_app(transport="streamable-http")

    assert app is not None


@pytest.mark.asyncio
async def test_server_run_async_rejects_http_transport_before_serving(monkeypatch):
    async def fail_if_called(*args, **kwargs):
        raise AssertionError("HTTP server should not start")

    monkeypatch.setattr(FastMCP, "run_http_async", fail_if_called)
    server = create_server(_configured(mcp_auth=MCPAuthConfig(mode="off")))

    with pytest.raises(ValueError, match="CRISP_MCP_AUTH_MODE=shared-bearer"):
        await server.run_async("streamable-http", show_banner=False)
