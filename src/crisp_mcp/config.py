"""Runtime configuration for the Crisp MCP server."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

DEFAULT_API_BASE_URL = "https://api.crisp.chat/v1"
DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_MCP_AUTH_CLIENT_ID = "crisp-mcp-dev-client"
SUPPORTED_ENVIRONMENTS = ("local", "staging", "production")
SUPPORTED_MCP_AUTH_MODES = ("off", "shared-bearer")
HTTP_TRANSPORTS = {"http", "sse", "streamable-http"}
REQUIRED_CRISP_ENV_VARS = ("CRISP_TOKEN_ID", "CRISP_TOKEN_KEY", "CRISP_WEBSITE_ID")


@dataclass(frozen=True)
class MCPAuthConfig:
    mode: str = "off"
    bearer_token: str | None = None
    client_id: str = DEFAULT_MCP_AUTH_CLIENT_ID
    allow_unauthenticated_http: bool = False

    @property
    def is_enabled(self) -> bool:
        return self.mode == "shared-bearer"


@dataclass(frozen=True)
class CrispConfig:
    token_id: str | None = None
    token_key: str | None = None
    website_id: str | None = None
    api_base_url: str = DEFAULT_API_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    allow_writes: bool = False
    allow_destructive: bool = False
    environment: str = "local"
    env_file: str | None = None
    mcp_auth: MCPAuthConfig = field(default_factory=MCPAuthConfig)

    @property
    def has_credentials(self) -> bool:
        return bool(self.token_id and self.token_key)


def load_config(
    environ: Mapping[str, str] | None = None,
    *,
    env_name: str | None = None,
    env_file: str | os.PathLike[str] | None = None,
) -> CrispConfig:
    process_env = os.environ if environ is None else environ
    environment = _resolve_environment(process_env, env_name)
    dotenv_path = _resolve_env_file(process_env, environment, env_file)
    dotenv_env = _load_dotenv_values(dotenv_path)
    env = {**dotenv_env, **process_env}

    config = CrispConfig(
        token_id=_optional_env(env, "CRISP_TOKEN_ID"),
        token_key=_optional_env(env, "CRISP_TOKEN_KEY"),
        website_id=_optional_env(env, "CRISP_WEBSITE_ID"),
        api_base_url=_optional_env(env, "CRISP_API_BASE_URL")
        or DEFAULT_API_BASE_URL,
        timeout_seconds=_float_env(
            env,
            "CRISP_TIMEOUT_SECONDS",
            DEFAULT_TIMEOUT_SECONDS,
        ),
        allow_writes=_bool_env(env, "CRISP_ALLOW_WRITES", default=False),
        allow_destructive=_bool_env(
            env,
            "CRISP_ALLOW_DESTRUCTIVE",
            default=False,
        ),
        environment=environment,
        env_file=str(dotenv_path) if dotenv_path and dotenv_path.exists() else None,
        mcp_auth=_load_mcp_auth_config(env),
    )
    validate_required_crisp_config(config)
    return config


def validate_required_crisp_config(config: CrispConfig) -> None:
    missing = [
        env_name
        for env_name, value in (
            ("CRISP_TOKEN_ID", config.token_id),
            ("CRISP_TOKEN_KEY", config.token_key),
            ("CRISP_WEBSITE_ID", config.website_id),
        )
        if value is None or not value.strip()
    ]
    if missing:
        required = ", ".join(missing)
        raise ValueError(f"Missing required Crisp configuration: {required}")


def validate_http_auth_policy(config: CrispConfig, transport: str) -> None:
    if transport not in HTTP_TRANSPORTS:
        return
    if config.mcp_auth.is_enabled:
        return
    if config.mcp_auth.allow_unauthenticated_http:
        return

    raise ValueError(
        "HTTP MCP transports require local bearer auth. Set "
        "CRISP_MCP_AUTH_MODE=shared-bearer and CRISP_MCP_BEARER_TOKEN, or set "
        "CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP=true only for non-tunneled local "
        "debugging."
    )


def _resolve_environment(
    env: Mapping[str, str],
    env_name: str | None,
) -> str:
    environment = (env_name or _optional_env(env, "CRISP_ENV") or "local").strip()
    if environment not in SUPPORTED_ENVIRONMENTS:
        supported = ", ".join(SUPPORTED_ENVIRONMENTS)
        raise ValueError(f"CRISP_ENV must be one of: {supported}")
    return environment


def _resolve_env_file(
    env: Mapping[str, str],
    environment: str,
    env_file: str | os.PathLike[str] | None,
) -> Path | None:
    explicit = env_file or _optional_env(env, "CRISP_ENV_FILE")
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        if not path.exists():
            raise FileNotFoundError(f"Environment file not found: {path}")
        return path

    path = Path.cwd() / f".env.{environment}"
    return path if path.exists() else None


def _load_dotenv_values(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    return {
        key: value
        for key, value in dotenv_values(path).items()
        if value is not None
    }


def _load_mcp_auth_config(env: Mapping[str, str]) -> MCPAuthConfig:
    mode = (_optional_env(env, "CRISP_MCP_AUTH_MODE") or "off").lower()
    if mode not in SUPPORTED_MCP_AUTH_MODES:
        supported = ", ".join(SUPPORTED_MCP_AUTH_MODES)
        raise ValueError(f"CRISP_MCP_AUTH_MODE must be one of: {supported}")

    bearer_token = None
    if mode == "shared-bearer":
        bearer_token = _optional_env(env, "CRISP_MCP_BEARER_TOKEN")
        if bearer_token is None:
            raise ValueError(
                "CRISP_MCP_BEARER_TOKEN is required for shared-bearer auth"
            )

    return MCPAuthConfig(
        mode=mode,
        bearer_token=bearer_token,
        client_id=_optional_env(env, "CRISP_MCP_AUTH_CLIENT_ID")
        or DEFAULT_MCP_AUTH_CLIENT_ID,
        allow_unauthenticated_http=_bool_env(
            env,
            "CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP",
            default=False,
        ),
    )


def _optional_env(env: Mapping[str, str], name: str) -> str | None:
    value = env.get(name)
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _float_env(
    env: Mapping[str, str],
    name: str,
    default: float,
) -> float:
    value = _optional_env(env, name)
    if value is None:
        return default

    parsed = float(value)
    if parsed <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return parsed


def _bool_env(
    env: Mapping[str, str],
    name: str,
    *,
    default: bool,
) -> bool:
    value = _optional_env(env, name)
    if value is None:
        return default

    normalized = value.lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean value")
