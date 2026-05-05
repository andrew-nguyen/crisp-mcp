import pytest

from crisp_mcp.config import load_config
from crisp_mcp.rest import CrispRestClient


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_get_website_read_only():
    config = load_config()
    if not (config.has_credentials and config.website_id):
        pytest.skip(
            "CRISP_TOKEN_ID, CRISP_TOKEN_KEY, and CRISP_WEBSITE_ID are required"
        )

    result = await CrispRestClient(config).request(
        "GET",
        "/website/{website_id}",
        path_params={"website_id": config.website_id},
    )

    assert result["status_code"] == 200
    assert result["data"]["website_id"] == config.website_id
