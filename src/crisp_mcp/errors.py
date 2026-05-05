"""Error types and token-safe formatting."""

from __future__ import annotations

import json
import re
from typing import Any

_BASIC_AUTH_RE = re.compile(
    r"(authorization[\"']?\s*[:=]\s*[\"']?)?basic\s+[A-Za-z0-9+/=_:.-]+",
    re.IGNORECASE,
)


class CrispMCPError(Exception):
    """Base exception for local MCP server errors."""


class CrispAPIError(CrispMCPError):
    """Token-safe error raised for Crisp REST API failures."""

    def __init__(
        self,
        *,
        status_code: int | None,
        reason: str,
        detail: Any = None,
        secrets: tuple[str, ...] = (),
    ) -> None:
        self.status_code = status_code
        self.reason = reason
        self.detail = detail
        self.secrets = tuple(secret for secret in secrets if secret)
        super().__init__(str(self))

    def __str__(self) -> str:
        status = "transport" if self.status_code is None else str(self.status_code)
        message = f"Crisp API error ({status}): {self.reason}"
        if self.detail is not None:
            message = f"{message}: {format_safe_error(self.detail, self.secrets)}"
        return message


def format_safe_error(value: Any, secrets: tuple[str, ...] = ()) -> str:
    """Render error details while redacting credentials and auth material."""
    if isinstance(value, str):
        rendered = value
    else:
        rendered = json.dumps(value, default=str, sort_keys=True)

    rendered = _BASIC_AUTH_RE.sub("[redacted authorization]", rendered)
    for secret in secrets:
        if secret:
            rendered = rendered.replace(secret, "[redacted]")
    return rendered
