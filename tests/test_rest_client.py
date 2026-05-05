import base64

import httpx
import pytest

from crisp_mcp.config import CrispConfig
from crisp_mcp.errors import CrispAPIError, CrispMCPError
from crisp_mcp.rest import CrispRestClient, interpolate_path


def _config() -> CrispConfig:
    return CrispConfig(
        token_id="token-id",
        token_key="token-key",
        website_id="website-id",
    )


@pytest.mark.asyncio
async def test_request_sends_basic_auth_and_website_tier(httpx_mock):
    httpx_mock.add_response(
        method="GET",
        url="https://api.crisp.chat/v1/website/website-id",
        json={"error": False, "data": {"website_id": "website-id"}},
    )

    result = await CrispRestClient(_config()).request(
        "GET",
        "/website/{website_id}",
        path_params={"website_id": "website-id"},
    )

    request = httpx_mock.get_requests()[0]
    expected_auth = base64.b64encode(b"token-id:token-key").decode()
    assert request.headers["authorization"] == f"Basic {expected_auth}"
    assert request.headers["x-crisp-tier"] == "website"
    assert result["status_code"] == 200
    assert result["data"] == {"website_id": "website-id"}


@pytest.mark.asyncio
async def test_request_preserves_query_and_json_body(httpx_mock):
    httpx_mock.add_response(
        method="PATCH",
        url="https://api.crisp.chat/v1/website/website-id/conversation/session-id?include=meta",
        json={"error": False, "data": {"ok": True}},
    )

    await CrispRestClient(_config()).request(
        "PATCH",
        "/website/{website_id}/conversation/{session_id}",
        path_params={"website_id": "website-id", "session_id": "session-id"},
        query={"include": "meta", "skip": None},
        body={"state": "resolved"},
    )

    request = httpx_mock.get_requests()[0]
    assert request.url.query == b"include=meta"
    assert request.read() == b'{"state":"resolved"}'


@pytest.mark.asyncio
async def test_request_handles_head_and_empty_body_responses(httpx_mock):
    httpx_mock.add_response(
        method="HEAD",
        url="https://api.crisp.chat/v1/website/website-id",
        status_code=200,
    )
    httpx_mock.add_response(
        method="DELETE",
        url="https://api.crisp.chat/v1/website/website-id/conversation/session-id",
        status_code=204,
    )

    head_result = await CrispRestClient(_config()).request(
        "HEAD",
        "/website/{website_id}",
        path_params={"website_id": "website-id"},
    )
    delete_result = await CrispRestClient(_config()).request(
        "DELETE",
        "/website/{website_id}/conversation/{session_id}",
        path_params={"website_id": "website-id", "session_id": "session-id"},
    )

    assert head_result["data"] is None
    assert head_result["status_code"] == 200
    assert delete_result["data"] is None
    assert delete_result["status_code"] == 204


@pytest.mark.asyncio
async def test_request_converts_crisp_error_payload_to_safe_exception(httpx_mock):
    httpx_mock.add_response(
        method="GET",
        url="https://api.crisp.chat/v1/website/website-id",
        status_code=403,
        json={
            "error": True,
            "reason": "invalid_session",
            "data": {"authorization": "Basic leaked token-key"},
        },
    )

    with pytest.raises(CrispAPIError) as exc_info:
        await CrispRestClient(_config()).request(
            "GET",
            "/website/{website_id}",
            path_params={"website_id": "website-id"},
        )

    error = exc_info.value
    assert error.status_code == 403
    assert error.reason == "invalid_session"
    assert "token-key" not in str(error)
    assert "Basic" not in str(error)


@pytest.mark.asyncio
async def test_request_converts_malformed_json_success_to_error(httpx_mock):
    httpx_mock.add_response(
        method="GET",
        url="https://api.crisp.chat/v1/website/website-id",
        text="{not-json",
    )

    with pytest.raises(CrispAPIError) as exc_info:
        await CrispRestClient(_config()).request(
            "GET",
            "/website/{website_id}",
            path_params={"website_id": "website-id"},
        )

    assert exc_info.value.reason == "invalid_json"


@pytest.mark.asyncio
async def test_request_converts_transport_errors(httpx_mock):
    httpx_mock.add_exception(httpx.ConnectError("network down"))

    with pytest.raises(CrispAPIError) as exc_info:
        await CrispRestClient(_config()).request(
            "GET",
            "/website/{website_id}",
            path_params={"website_id": "website-id"},
        )

    assert exc_info.value.status_code is None
    assert exc_info.value.reason == "request_error"


def test_interpolate_path_encodes_values_and_rejects_missing_or_unknown():
    path = interpolate_path(
        "/website/{website_id}/conversation/{session_id}",
        {"website_id": "site/id", "session_id": "session id"},
    )

    assert path == "/website/site%2Fid/conversation/session%20id"

    with pytest.raises(ValueError, match="Missing path parameter"):
        interpolate_path("/website/{website_id}", {})

    with pytest.raises(ValueError, match="Unknown path parameter"):
        interpolate_path("/website/{website_id}", {"website_id": "site", "x": "y"})


def test_client_requires_token_pair():
    with pytest.raises(CrispMCPError):
        CrispRestClient(CrispConfig(token_id="token-id", token_key=None))
