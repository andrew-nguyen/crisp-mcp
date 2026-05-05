"""FastMCP tool and resource registration."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from crisp_mcp.catalog import (
    CATALOG,
    Endpoint,
    EndpointSafety,
    filter_operations,
    get_operation,
    validate_operation_call,
)
from crisp_mcp.config import CrispConfig
from crisp_mcp.errors import CrispMCPError
from crisp_mcp.rest import CrispRestClient


def register_tools(server: FastMCP, config: CrispConfig) -> None:
    @server.tool(
        name="crisp_server_info",
        tags={"catalog", "metadata", "read"},
        annotations={
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    def crisp_server_info() -> dict[str, Any]:
        """Return server configuration metadata without exposing secrets."""
        return _server_info_payload(config)

    @server.tool(
        name="crisp_list_operations",
        tags={"catalog", "read"},
        annotations={
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    def crisp_list_operations(
        method: str | None = None,
        tag: str | None = None,
        safety: str | None = None,
        starred: bool | None = None,
    ) -> list[dict[str, Any]]:
        """List known Crisp REST operations."""
        return [
            endpoint.to_dict()
            for endpoint in filter_operations(
                method=method,
                tag=tag,
                safety=safety,
                starred=starred,
            )
        ]

    @server.tool(
        name="crisp_get_operation",
        tags={"catalog", "read"},
        annotations={
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    def crisp_get_operation(operation_id: str) -> dict[str, Any]:
        """Return metadata for one Crisp REST operation."""
        return get_operation(operation_id).to_dict()

    @server.tool(
        name="crisp_call_read_operation",
        tags={"read"},
        annotations={
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def crisp_call_read_operation(
        operation_id: str,
        path_params: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Call a read-only Crisp REST operation."""
        operation_path_params = _with_default_website_id(config, path_params)
        endpoint = validate_operation_call(
            operation_id,
            expected_safety=EndpointSafety.READ,
            path_params=operation_path_params,
        )
        return await _call_endpoint(config, endpoint, operation_path_params, query=query)

    @server.tool(
        name="crisp_call_write_operation",
        tags={"write"},
        annotations={
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
    )
    async def crisp_call_write_operation(
        operation_id: str,
        path_params: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | list[Any] | None = None,
    ) -> dict[str, Any]:
        """Call a non-destructive Crisp REST mutation."""
        if not config.allow_writes:
            raise CrispMCPError("CRISP_ALLOW_WRITES must be true to call write operations")
        operation_path_params = _with_default_website_id(config, path_params)
        endpoint = validate_operation_call(
            operation_id,
            expected_safety=EndpointSafety.WRITE,
            path_params=operation_path_params,
        )
        return await _call_endpoint(
            config,
            endpoint,
            operation_path_params,
            query=query,
            body=body,
        )

    @server.tool(
        name="crisp_call_destructive_operation",
        tags={"destructive"},
        annotations={
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": True,
        },
    )
    async def crisp_call_destructive_operation(
        operation_id: str,
        path_params: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | list[Any] | None = None,
        confirm_destructive: bool = False,
    ) -> dict[str, Any]:
        """Call a destructive Crisp REST mutation after explicit confirmation."""
        if not config.allow_destructive:
            raise CrispMCPError(
                "CRISP_ALLOW_DESTRUCTIVE must be true to call destructive operations"
            )
        if not confirm_destructive:
            raise CrispMCPError(
                "confirm_destructive must be true to call destructive operations"
            )
        operation_path_params = _with_default_website_id(config, path_params)
        endpoint = validate_operation_call(
            operation_id,
            expected_safety=EndpointSafety.DESTRUCTIVE,
            path_params=operation_path_params,
        )
        return await _call_endpoint(
            config,
            endpoint,
            operation_path_params,
            query=query,
            body=body,
        )

    @server.resource(
        "crisp://server-info",
        name="crisp_server_info",
        mime_type="application/json",
        tags={"catalog", "metadata", "read"},
        annotations={"readOnlyHint": True},
    )
    def crisp_server_info_resource() -> dict[str, Any]:
        return _server_info_payload(config)

    @server.resource(
        "crisp://operations",
        name="crisp_operations",
        mime_type="application/json",
        tags={"catalog", "read"},
        annotations={"readOnlyHint": True},
    )
    def crisp_operations_resource() -> list[dict[str, Any]]:
        return [endpoint.to_dict() for endpoint in CATALOG]

    @server.resource(
        "crisp://operations/{operation_id}",
        name="crisp_operation",
        mime_type="application/json",
        tags={"catalog", "read"},
        annotations={"readOnlyHint": True},
    )
    def crisp_operation_resource(operation_id: str) -> dict[str, Any]:
        return get_operation(operation_id).to_dict()


async def _call_endpoint(
    config: CrispConfig,
    endpoint: Endpoint,
    path_params: dict[str, Any],
    *,
    query: dict[str, Any] | None = None,
    body: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    return await CrispRestClient(config).request(
        endpoint.method,
        endpoint.path_template,
        path_params=path_params,
        query=query,
        body=body,
    )


def _with_default_website_id(
    config: CrispConfig,
    path_params: dict[str, Any] | None,
) -> dict[str, Any]:
    resolved = dict(path_params or {})
    if "website_id" not in resolved and config.website_id:
        resolved["website_id"] = config.website_id
    return resolved


def _server_info_payload(config: CrispConfig) -> dict[str, Any]:
    return {
        "name": "crisp-mcp",
        "api_base_url": config.api_base_url,
        "credentials_configured": config.has_credentials,
        "website_id_configured": bool(config.website_id),
        "allow_writes": config.allow_writes,
        "allow_destructive": config.allow_destructive,
        "operation_count": len(CATALOG),
        "scope": {
            "api": "Crisp REST API v1",
            "auth_tier": "website",
            "workspace": "single",
        },
    }
