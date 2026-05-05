"""Command-line entry point for the Crisp MCP server."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version

from crisp_mcp.config import (
    SUPPORTED_ENVIRONMENTS,
    load_config,
    validate_http_auth_policy,
)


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
    parser.add_argument(
        "--host",
        default=None,
        help="host address for HTTP transports",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="port for HTTP transports",
    )
    parser.add_argument(
        "--path",
        default=None,
        help="endpoint path for HTTP transports",
    )

    args = parser.parse_args(argv)
    if args.version:
        print(f"crisp-mcp {_package_version()}")
        return 0

    try:
        config = load_config(env_name=args.env)
        validate_http_auth_policy(config, args.transport)
    except (FileNotFoundError, ValueError) as exc:
        print(f"{parser.prog}: error: {exc}", file=sys.stderr)
        return 2

    transport_kwargs = {
        key: value
        for key, value in {
            "host": args.host,
            "port": args.port,
            "path": args.path,
        }.items()
        if value is not None
    }
    create_server(config).run(transport=args.transport, **transport_kwargs)
    return 0


def create_server(config):
    from crisp_mcp.server import create_server as _create_server

    return _create_server(config)


def _package_version() -> str:
    try:
        return version("crisp-mcp")
    except PackageNotFoundError:
        return "0.1.0"
