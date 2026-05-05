import pytest

from crisp_mcp.config import CrispConfig
from crisp_mcp.server import create_server


@pytest.mark.asyncio
async def test_fastmcp_lists_tools_and_resources_with_required_config():
    server = create_server(
        CrispConfig(
            token_id="token-id",
            token_key="token-key",
            website_id="website-id",
        )
    )

    tools = {tool.name: tool for tool in await server.list_tools()}
    resources = {str(resource.uri) for resource in await server.list_resources()}
    templates = {
        str(template.uri_template)
        for template in await server.list_resource_templates()
    }

    assert {
        "crisp_server_info",
        "crisp_list_operations",
        "crisp_get_operation",
        "crisp_call_read_operation",
        "crisp_call_write_operation",
        "crisp_call_destructive_operation",
    } <= set(tools)
    assert tools["crisp_call_read_operation"].annotations.readOnlyHint is True
    assert tools["crisp_call_write_operation"].annotations.destructiveHint is False
    assert tools["crisp_call_destructive_operation"].annotations.destructiveHint is True
    assert "crisp://operations" in resources
    assert "crisp://operations/{operation_id}" in templates
