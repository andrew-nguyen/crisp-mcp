import json

import pytest
from fastmcp import FastMCP

from crisp_mcp.auth import SharedBearerTokenVerifier
from crisp_mcp.config import CrispConfig, MCPAuthConfig
from crisp_mcp.server import create_server


@pytest.mark.asyncio
async def test_create_server_registers_placeholder_tools_without_credentials():
    server = create_server(
        CrispConfig(token_id=None, token_key=None, website_id=None)
    )

    tools = await server.list_tools()
    by_name = {tool.name: tool for tool in tools}

    assert isinstance(server, FastMCP)
    assert {"crisp_server_info", "crisp_list_operations"} <= set(by_name)
    assert by_name["crisp_server_info"].annotations.readOnlyHint is True
    assert by_name["crisp_list_operations"].annotations.readOnlyHint is True


@pytest.mark.asyncio
async def test_create_server_registers_placeholder_resources_without_credentials():
    server = create_server(
        CrispConfig(token_id=None, token_key=None, website_id=None)
    )

    resources = await server.list_resources()
    uris = {str(resource.uri) for resource in resources}

    assert {"crisp://server-info", "crisp://operations"} <= uris


@pytest.mark.asyncio
async def test_server_info_resource_masks_credentials():
    server = create_server(
        CrispConfig(
            token_id="token-id",
            token_key="token-key",
            website_id="website-id",
        )
    )

    result = await server.read_resource("crisp://server-info")
    payload = json.loads(result.contents[0].content)

    assert payload["credentials_configured"] is True
    assert payload["website_id_configured"] is True
    assert "token-id" not in result.contents[0].content
    assert "token-key" not in result.contents[0].content


def test_create_server_has_no_auth_provider_by_default():
    server = create_server(CrispConfig())

    assert server.auth is None


def test_create_server_adds_auth_provider_for_shared_bearer_mode():
    server = create_server(
        CrispConfig(
            mcp_auth=MCPAuthConfig(
                mode="shared-bearer",
                bearer_token="test-token",
            )
        )
    )

    assert isinstance(server.auth, SharedBearerTokenVerifier)
