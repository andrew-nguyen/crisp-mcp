"""FastMCP server construction."""

from fastmcp import FastMCP

from crisp_mcp.auth import SharedBearerTokenVerifier
from crisp_mcp.config import CrispConfig, load_config
from crisp_mcp.tools import register_tools


def create_server(config: CrispConfig | None = None) -> FastMCP:
    resolved_config = config if config is not None else load_config()
    auth = None
    if resolved_config.mcp_auth.is_enabled:
        if resolved_config.mcp_auth.bearer_token is None:
            raise ValueError("CRISP_MCP_BEARER_TOKEN is required for MCP auth")
        auth = SharedBearerTokenVerifier(
            bearer_token=resolved_config.mcp_auth.bearer_token,
            client_id=resolved_config.mcp_auth.client_id,
        )

    server = FastMCP("Crisp REST API", auth=auth)
    register_tools(server, resolved_config)
    return server


mcp = create_server()
