"""Crisp REST MCP server package."""

from crisp_mcp.cli import main

__all__ = ["create_server", "main", "mcp"]


def __getattr__(name: str):
    if name in {"create_server", "mcp"}:
        from crisp_mcp import server

        return getattr(server, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
