"""FastMCP server construction."""

from fastmcp import FastMCP

from crisp_mcp.config import CrispConfig, load_config
from crisp_mcp.tools import register_tools


def create_server(config: CrispConfig | None = None) -> FastMCP:
    resolved_config = config if config is not None else load_config()
    server = FastMCP("Crisp REST API")
    register_tools(server, resolved_config)
    return server


mcp = create_server()
