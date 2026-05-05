import json

import pytest

from crisp_mcp.config import CrispConfig
from crisp_mcp.server import create_server


def _configured(**overrides):
    values = {
        "token_id": "token-id",
        "token_key": "token-key",
        "website_id": "website-id",
    }
    values.update(overrides)
    return CrispConfig(**values)


def _tool_json(result):
    if result.structured_content is not None:
        return result.structured_content.get("result", result.structured_content)
    return json.loads(result.content[0].text)


@pytest.mark.asyncio
async def test_catalog_tools_return_operations():
    server = create_server(CrispConfig())

    listed = _tool_json(await server.call_tool("crisp_list_operations", {}))
    operation = _tool_json(
        await server.call_tool(
            "crisp_get_operation",
            {"operation_id": "get.a.website"},
        )
    )

    assert len(listed) == 152
    assert operation["operation_id"] == "get.a.website"
    assert operation["safety"] == "read"


@pytest.mark.asyncio
async def test_read_operation_dispatches_to_rest_client(httpx_mock):
    httpx_mock.add_response(
        method="GET",
        url="https://api.crisp.chat/v1/website/website-id",
        json={"error": False, "data": {"website_id": "website-id"}},
    )
    server = create_server(_configured())

    result = _tool_json(
        await server.call_tool(
            "crisp_call_read_operation",
            {
                "operation_id": "get.a.website",
                "path_params": {"website_id": "website-id"},
            },
        )
    )

    assert result["data"] == {"website_id": "website-id"}
    assert httpx_mock.get_requests()[0].headers["x-crisp-tier"] == "website"


@pytest.mark.asyncio
async def test_read_operation_uses_configured_default_website_id(httpx_mock):
    httpx_mock.add_response(
        method="GET",
        url="https://api.crisp.chat/v1/website/website-id",
        json={"error": False, "data": {"website_id": "website-id"}},
    )
    server = create_server(_configured())

    result = _tool_json(
        await server.call_tool(
            "crisp_call_read_operation",
            {"operation_id": "get.a.website"},
        )
    )

    assert result["data"] == {"website_id": "website-id"}


@pytest.mark.asyncio
async def test_write_operation_requires_runtime_write_gate(httpx_mock):
    server = create_server(_configured(allow_writes=False))

    with pytest.raises(Exception, match="CRISP_ALLOW_WRITES"):
        await server.call_tool(
            "crisp_call_write_operation",
            {
                "operation_id": "update.website.settings",
                "path_params": {"website_id": "website-id"},
                "body": {"settings": {}},
            },
        )

    httpx_mock.add_response(
        method="PATCH",
        url="https://api.crisp.chat/v1/website/website-id/settings",
        json={"error": False, "data": {"ok": True}},
    )
    server = create_server(_configured(allow_writes=True))

    result = _tool_json(
        await server.call_tool(
            "crisp_call_write_operation",
            {
                "operation_id": "update.website.settings",
                "path_params": {"website_id": "website-id"},
                "body": {"settings": {}},
            },
        )
    )

    assert result["data"] == {"ok": True}


@pytest.mark.asyncio
async def test_destructive_operation_requires_env_gate_and_confirmation(httpx_mock):
    server = create_server(_configured(allow_destructive=False))

    with pytest.raises(Exception, match="CRISP_ALLOW_DESTRUCTIVE"):
        await server.call_tool(
            "crisp_call_destructive_operation",
            {
                "operation_id": "roll.verify.key",
                "path_params": {"website_id": "website-id"},
                "confirm_destructive": True,
            },
        )

    server = create_server(_configured(allow_destructive=True))
    with pytest.raises(Exception, match="confirm_destructive"):
        await server.call_tool(
            "crisp_call_destructive_operation",
            {
                "operation_id": "roll.verify.key",
                "path_params": {"website_id": "website-id"},
            },
        )

    httpx_mock.add_response(
        method="POST",
        url="https://api.crisp.chat/v1/website/website-id/verify/key",
        json={"error": False, "data": {"rolled": True}},
    )

    result = _tool_json(
        await server.call_tool(
            "crisp_call_destructive_operation",
            {
                "operation_id": "roll.verify.key",
                "path_params": {"website_id": "website-id"},
                "confirm_destructive": True,
            },
        )
    )

    assert result["data"] == {"rolled": True}


@pytest.mark.asyncio
async def test_read_tool_cannot_invoke_write_operation():
    server = create_server(_configured())

    with pytest.raises(Exception, match="requires write"):
        await server.call_tool(
            "crisp_call_read_operation",
            {
                "operation_id": "update.website.settings",
                "path_params": {"website_id": "website-id"},
            },
        )
