"""Direct Crisp REST API client."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

import httpx

from crisp_mcp.config import CrispConfig
from crisp_mcp.errors import CrispAPIError, CrispMCPError

ALLOWED_METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"}
_PATH_PARAM_RE = re.compile(r"{([A-Za-z_][A-Za-z0-9_]*)}")
_PRESERVED_HEADERS = {
    "content-type",
    "etag",
    "x-ratelimit-limit",
    "x-ratelimit-remaining",
    "x-ratelimit-reset",
}


class CrispRestClient:
    def __init__(self, config: CrispConfig) -> None:
        if not config.token_id or not config.token_key:
            raise CrispMCPError("CRISP_TOKEN_ID and CRISP_TOKEN_KEY are required")
        self._config = config
        self._secrets = (config.token_id, config.token_key)

    async def request(
        self,
        method: str,
        path_template: str,
        *,
        path_params: Mapping[str, Any] | None = None,
        query: Mapping[str, Any] | None = None,
        body: Any = None,
    ) -> dict[str, Any]:
        method = method.upper()
        if method not in ALLOWED_METHODS:
            raise ValueError(f"Unsupported HTTP method: {method}")

        path = interpolate_path(path_template, path_params or {})
        url = _build_url(self._config.api_base_url, path)
        request_kwargs: dict[str, Any] = {
            "params": _clean_query(query),
        }
        if body is not None:
            request_kwargs["json"] = body

        try:
            async with httpx.AsyncClient(
                auth=httpx.BasicAuth(
                    self._config.token_id,
                    self._config.token_key,
                ),
                headers={"X-Crisp-Tier": "website"},
                timeout=self._config.timeout_seconds,
            ) as client:
                response = await client.request(method, url, **request_kwargs)
        except httpx.TimeoutException as exc:
            raise CrispAPIError(
                status_code=None,
                reason="request_timeout",
                detail=str(exc),
                secrets=self._secrets,
            ) from exc
        except httpx.RequestError as exc:
            raise CrispAPIError(
                status_code=None,
                reason="request_error",
                detail=str(exc),
                secrets=self._secrets,
            ) from exc

        return self._normalize_response(method, response)

    def _normalize_response(
        self,
        method: str,
        response: httpx.Response,
    ) -> dict[str, Any]:
        body = _parse_response_body(method, response, secrets=self._secrets)
        if response.status_code >= 400:
            raise _api_error_from_response(response, body, self._secrets)

        if isinstance(body, dict) and body.get("error") is True:
            raise CrispAPIError(
                status_code=response.status_code,
                reason=str(body.get("reason") or "api_error"),
                detail=body.get("data"),
                secrets=self._secrets,
            )

        data = body.get("data") if isinstance(body, dict) and "data" in body else body
        reason = body.get("reason") if isinstance(body, dict) else None
        return {
            "status_code": response.status_code,
            "reason": reason,
            "data": data,
            "headers": _preserved_headers(response.headers),
        }


def interpolate_path(path_template: str, path_params: Mapping[str, Any]) -> str:
    expected = set(_PATH_PARAM_RE.findall(path_template))
    provided = set(path_params)
    missing = sorted(expected - provided)
    if missing:
        raise ValueError(f"Missing path parameter: {missing[0]}")
    unknown = sorted(provided - expected)
    if unknown:
        raise ValueError(f"Unknown path parameter: {unknown[0]}")
    if ".." in path_template.split("/"):
        raise ValueError("Path template must not contain parent traversal")

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        value = path_params[name]
        if value is None:
            raise ValueError(f"Missing path parameter: {name}")
        return quote(str(value), safe="")

    path = _PATH_PARAM_RE.sub(replace, path_template)
    if not path.startswith("/"):
        path = f"/{path}"
    return path


def _build_url(api_base_url: str, path: str) -> str:
    base = api_base_url.rstrip("/")
    normalized_path = path.lstrip("/")
    if base.endswith("/v1") and normalized_path.startswith("v1/"):
        normalized_path = normalized_path.removeprefix("v1/")
    return f"{base}/{normalized_path}"


def _clean_query(query: Mapping[str, Any] | None) -> dict[str, Any]:
    if not query:
        return {}
    return {key: value for key, value in query.items() if value is not None}


def _parse_response_body(
    method: str,
    response: httpx.Response,
    *,
    secrets: tuple[str, ...],
) -> Any:
    if method == "HEAD" or not response.content:
        return None
    try:
        return response.json()
    except ValueError as exc:
        raise CrispAPIError(
            status_code=response.status_code,
            reason="invalid_json",
            detail=response.text,
            secrets=secrets,
        ) from exc


def _api_error_from_response(
    response: httpx.Response,
    body: Any,
    secrets: tuple[str, ...],
) -> CrispAPIError:
    if isinstance(body, dict):
        reason = str(body.get("reason") or response.reason_phrase or "http_error")
        detail = body.get("data")
    else:
        reason = response.reason_phrase or "http_error"
        detail = response.text
    return CrispAPIError(
        status_code=response.status_code,
        reason=reason,
        detail=detail,
        secrets=secrets,
    )


def _preserved_headers(headers: httpx.Headers) -> dict[str, str]:
    return {
        key.lower(): value
        for key, value in headers.items()
        if key.lower() in _PRESERVED_HEADERS
    }
