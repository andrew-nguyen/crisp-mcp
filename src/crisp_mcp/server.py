"""FastMCP server construction."""

from typing import Any

import fastmcp
from fastmcp import FastMCP

from crisp_mcp.auth import SharedBearerTokenVerifier
from crisp_mcp.config import (
    CrispConfig,
    load_config,
    validate_http_auth_policy,
    validate_required_crisp_config,
)
from crisp_mcp.tools import register_tools


class CrispFastMCP(FastMCP):
    """FastMCP server with Crisp-specific HTTP auth policy enforcement."""

    def __init__(
        self,
        *args: Any,
        crisp_config: CrispConfig,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._crisp_config = crisp_config

    async def run_async(
        self,
        transport: str | None = None,
        show_banner: bool | None = None,
        **transport_kwargs: Any,
    ) -> None:
        resolved_transport = (
            transport if transport is not None else fastmcp.settings.transport
        )
        validate_http_auth_policy(self._crisp_config, resolved_transport)
        await super().run_async(
            transport=transport,
            show_banner=show_banner,
            **transport_kwargs,
        )

    def http_app(
        self,
        path: str | None = None,
        middleware: list[Any] | None = None,
        json_response: bool | None = None,
        stateless_http: bool | None = None,
        transport: str = "http",
        event_store: Any | None = None,
        retry_interval: int | None = None,
    ) -> Any:
        validate_http_auth_policy(self._crisp_config, transport)
        return super().http_app(
            path=path,
            middleware=middleware,
            json_response=json_response,
            stateless_http=stateless_http,
            transport=transport,
            event_store=event_store,
            retry_interval=retry_interval,
        )


def create_server(config: CrispConfig | None = None) -> FastMCP:
    resolved_config = config if config is not None else load_config()
    validate_required_crisp_config(resolved_config)
    auth = None
    if resolved_config.mcp_auth.is_enabled:
        if resolved_config.mcp_auth.bearer_token is None:
            raise ValueError("CRISP_MCP_BEARER_TOKEN is required for MCP auth")
        auth = SharedBearerTokenVerifier(
            bearer_token=resolved_config.mcp_auth.bearer_token,
            client_id=resolved_config.mcp_auth.client_id,
        )

    server = CrispFastMCP("Crisp REST API", auth=auth, crisp_config=resolved_config)
    register_tools(server, resolved_config)
    return server


mcp = create_server()
