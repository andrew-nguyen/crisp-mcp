"""Local MCP authentication providers."""

from __future__ import annotations

import secrets

from fastmcp.server.auth import AccessToken, TokenVerifier


class SharedBearerTokenVerifier(TokenVerifier):
    """Validate a single shared bearer token for dev-server HTTP access."""

    def __init__(
        self,
        *,
        bearer_token: str,
        client_id: str,
    ) -> None:
        super().__init__()
        self._bearer_token = bearer_token
        self._client_id = client_id

    async def verify_token(self, token: str) -> AccessToken | None:
        if not secrets.compare_digest(token, self._bearer_token):
            return None

        return AccessToken(
            token=token,
            client_id=self._client_id,
            scopes=[],
        )
