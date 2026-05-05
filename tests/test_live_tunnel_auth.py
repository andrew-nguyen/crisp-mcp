import os

import httpx
import pytest
from fastmcp import Client


def _live_tunnel_config() -> tuple[str, str]:
    url = os.environ.get("CRISP_MCP_LIVE_TUNNEL_URL")
    token = os.environ.get("CRISP_MCP_BEARER_TOKEN")
    if not (url and token):
        pytest.skip(
            "CRISP_MCP_LIVE_TUNNEL_URL and CRISP_MCP_BEARER_TOKEN are required"
        )
    return url, token


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_tunnel_rejects_missing_and_wrong_bearer_token():
    url, _token = _live_tunnel_config()

    async with httpx.AsyncClient(timeout=10) as client:
        missing = await client.get(url)
        wrong = await client.get(url, headers={"Authorization": "Bearer wrong-token"})

    assert missing.status_code == 401
    assert wrong.status_code == 401


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_tunnel_accepts_bearer_token_for_mcp_listing():
    url, token = _live_tunnel_config()
    client = Client(url, auth=token)

    async with client:
        tools = await client.list_tools()

    assert {tool.name for tool in tools} >= {
        "crisp_server_info",
        "crisp_list_operations",
    }
