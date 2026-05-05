import pytest

from crisp_mcp.config import load_config
from crisp_mcp.server import create_server


def _tool_json(result):
    if result.structured_content is not None:
        return result.structured_content.get("result", result.structured_content)
    raise AssertionError("expected structured tool output")


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_list_conversations_and_fetch_messages_without_website_id():
    try:
        config = load_config()
    except ValueError as exc:
        pytest.skip(str(exc))

    server = create_server(config)
    conversations_result = _tool_json(
        await server.call_tool(
            "crisp_call_read_operation",
            {
                "operation_id": "list.conversations",
                "path_params": {"page_number": "1"},
            },
        )
    )

    assert conversations_result["status_code"] in {200, 206}
    conversations = conversations_result["data"]
    assert isinstance(conversations, list)
    if not conversations:
        pytest.skip("configured Crisp workspace has no conversations to inspect")

    session_id = conversations[0].get("session_id")
    assert isinstance(session_id, str)

    messages_result = _tool_json(
        await server.call_tool(
            "crisp_call_read_operation",
            {
                "operation_id": "get.messages.in.conversation",
                "path_params": {"session_id": session_id},
            },
        )
    )

    assert messages_result["status_code"] == 200
    assert isinstance(messages_result["data"], list)
