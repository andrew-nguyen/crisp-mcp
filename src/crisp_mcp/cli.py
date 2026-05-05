"""Command-line entry point for the Crisp MCP server."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version

from crisp_mcp.config import SUPPORTED_ENVIRONMENTS, load_config


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="crisp-mcp",
        description="Run the Crisp REST FastMCP server.",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="print the package version and exit",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "http", "sse", "streamable-http"),
        default="stdio",
        help="FastMCP transport to run",
    )
    parser.add_argument(
        "--env",
        choices=SUPPORTED_ENVIRONMENTS,
        default=None,
        help="load .env.<env> before starting the server",
    )

    args = parser.parse_args(argv)
    if args.version:
        print(f"crisp-mcp {_package_version()}")
        return 0

    create_server(load_config(env_name=args.env)).run(transport=args.transport)
    return 0


def create_server(config):
    from crisp_mcp.server import create_server as _create_server

    return _create_server(config)


def _package_version() -> str:
    try:
        return version("crisp-mcp")
    except PackageNotFoundError:
        return "0.1.0"
