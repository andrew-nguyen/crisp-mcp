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
    get_query_parameter_specs,
    interpolate_operation_path,
    validate_operation_selection,
    validate_operation_query,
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
            _operation_payload(config, endpoint)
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
        return _operation_payload(config, get_operation(operation_id))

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
        endpoint = validate_operation_selection(
            operation_id,
            expected_safety=EndpointSafety.READ,
        )
        operation_path_params = _resolve_path_params(config, endpoint, path_params)
        interpolate_operation_path(endpoint, operation_path_params)
        operation_query = validate_operation_query(endpoint, query)
        return await _call_endpoint(
            config,
            endpoint,
            operation_path_params,
            query=operation_query,
        )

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
            raise CrispMCPError(
                "CRISP_ALLOW_WRITES must be true to call write operations"
            )
        endpoint = validate_operation_selection(
            operation_id,
            expected_safety=EndpointSafety.WRITE,
        )
        operation_path_params = _resolve_path_params(config, endpoint, path_params)
        interpolate_operation_path(endpoint, operation_path_params)
        operation_query = validate_operation_query(endpoint, query)
        return await _call_endpoint(
            config,
            endpoint,
            operation_path_params,
            query=operation_query,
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
        endpoint = validate_operation_selection(
            operation_id,
            expected_safety=EndpointSafety.DESTRUCTIVE,
        )
        operation_path_params = _resolve_path_params(config, endpoint, path_params)
        interpolate_operation_path(endpoint, operation_path_params)
        operation_query = validate_operation_query(endpoint, query)
        return await _call_endpoint(
            config,
            endpoint,
            operation_path_params,
            query=operation_query,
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
        return [_operation_payload(config, endpoint) for endpoint in CATALOG]

    @server.resource(
        "crisp://operations/{operation_id}",
        name="crisp_operation",
        mime_type="application/json",
        tags={"catalog", "read"},
        annotations={"readOnlyHint": True},
    )
    def crisp_operation_resource(operation_id: str) -> dict[str, Any]:
        return _operation_payload(config, get_operation(operation_id))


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


def _operation_payload(config: CrispConfig, endpoint: Endpoint) -> dict[str, Any]:
    payload = endpoint.to_dict()
    server_defaulted_path_parameters = [
        name for name in endpoint.path_parameters if name == "website_id"
    ]
    payload["server_defaulted_path_parameters"] = server_defaulted_path_parameters
    payload["client_required_path_parameters"] = [
        name
        for name in endpoint.path_parameters
        if name not in server_defaulted_path_parameters
    ]
    payload["usage_notes"] = []
    if "website_id" in server_defaulted_path_parameters:
        payload["usage_notes"].append(
            "website_id is owned by this MCP server; omit it from path_params."
        )
    payload["website_id_configured"] = bool(config.website_id)
    payload["query_parameter_specs"] = get_query_parameter_specs(endpoint)
    return payload


def _resolve_path_params(
    config: CrispConfig,
    endpoint: Endpoint,
    path_params: dict[str, Any] | None,
) -> dict[str, Any]:
    resolved = dict(path_params or {})
    if "website_id" not in endpoint.path_parameters:
        return resolved
    if "website_id" in resolved:
        raise CrispMCPError(
            "website_id is owned by this MCP server; omit it from path_params."
        )
    resolved["website_id"] = config.website_id
    return resolved


def _server_info_payload(config: CrispConfig) -> dict[str, Any]:
    return {
        "name": "crisp-mcp",
        "api_base_url": config.api_base_url,
        "credentials_configured": config.has_credentials,
        "website_id_configured": bool(config.website_id),
        "server_owned_path_parameters": ["website_id"],
        "allow_writes": config.allow_writes,
        "allow_destructive": config.allow_destructive,
        "operation_count": len(CATALOG),
        "scope": {
            "api": "Crisp REST API v1",
            "auth_tier": "website",
            "workspace": "single",
        },
    }
