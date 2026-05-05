import httpx
import pytest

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
async def test_shared_bearer_token_verifier_accepts_exact_token():
    verifier = SharedBearerTokenVerifier(
        bearer_token="test-token",
        client_id="test-client",
    )

    access_token = await verifier.verify_token("test-token")

    assert access_token is not None
    assert access_token.token == "test-token"
    assert access_token.client_id == "test-client"
    assert access_token.scopes == []


@pytest.mark.asyncio
async def test_shared_bearer_token_verifier_rejects_wrong_token():
    verifier = SharedBearerTokenVerifier(
        bearer_token="test-token",
        client_id="test-client",
    )

    assert await verifier.verify_token("wrong-token") is None


@pytest.mark.asyncio
async def test_http_app_requires_bearer_token_when_auth_enabled():
    server = create_server(
        _configured(
            mcp_auth=MCPAuthConfig(
                mode="shared-bearer",
                bearer_token="test-token",
                client_id="test-client",
            )
        )
    )
    app = server.http_app(path="/mcp", transport="streamable-http")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        response = await client.get("/mcp")

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_http_app_rejects_wrong_bearer_token_when_auth_enabled():
    server = create_server(
        _configured(
            mcp_auth=MCPAuthConfig(
                mode="shared-bearer",
                bearer_token="test-token",
                client_id="test-client",
            )
        )
    )
    app = server.http_app(path="/mcp", transport="streamable-http")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        headers={"Authorization": "Bearer wrong-token"},
    ) as client:
        response = await client.get("/mcp")

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_http_app_accepts_valid_bearer_token_before_protocol_handling():
    server = create_server(
        _configured(
            mcp_auth=MCPAuthConfig(
                mode="shared-bearer",
                bearer_token="test-token",
                client_id="test-client",
            )
        )
    )
    app = server.http_app(path="/mcp", transport="streamable-http")

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
            headers={"Authorization": "Bearer test-token"},
        ) as client:
            response = await client.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "unknown/method"},
            )

    assert response.status_code != 401
