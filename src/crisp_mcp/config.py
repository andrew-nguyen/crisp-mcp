"""Runtime configuration for the Crisp MCP server."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

DEFAULT_API_BASE_URL = "https://api.crisp.chat/v1"
DEFAULT_TIMEOUT_SECONDS = 10.0
SUPPORTED_ENVIRONMENTS = ("local", "staging", "production")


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

    return CrispConfig(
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
