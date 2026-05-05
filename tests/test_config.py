import pytest

from crisp_mcp.config import (
    CrispConfig,
    MCPAuthConfig,
    REQUIRED_CRISP_ENV_VARS,
    load_config,
    validate_http_auth_policy,
)


MCP_AUTH_ENV_VARS = (
    "CRISP_MCP_AUTH_MODE",
    "CRISP_MCP_BEARER_TOKEN",
    "CRISP_MCP_AUTH_CLIENT_ID",
    "CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP",
)


def clear_mcp_auth_env(monkeypatch):
    for name in MCP_AUTH_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def set_required_crisp_env(monkeypatch):
    monkeypatch.setenv("CRISP_TOKEN_ID", "token-id")
    monkeypatch.setenv("CRISP_TOKEN_KEY", "token-key")
    monkeypatch.setenv("CRISP_WEBSITE_ID", "website-id")


def clear_required_crisp_env(monkeypatch):
    for name in REQUIRED_CRISP_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_load_config_rejects_missing_required_crisp_config(monkeypatch):
    monkeypatch.delenv("CRISP_TOKEN_ID", raising=False)
    monkeypatch.delenv("CRISP_TOKEN_KEY", raising=False)
    monkeypatch.delenv("CRISP_WEBSITE_ID", raising=False)
    monkeypatch.delenv("CRISP_API_BASE_URL", raising=False)
    monkeypatch.delenv("CRISP_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("CRISP_ALLOW_WRITES", raising=False)
    monkeypatch.delenv("CRISP_ALLOW_DESTRUCTIVE", raising=False)
    monkeypatch.delenv("CRISP_ENV", raising=False)
    monkeypatch.delenv("CRISP_ENV_FILE", raising=False)
    clear_mcp_auth_env(monkeypatch)

    with pytest.raises(ValueError) as exc_info:
        load_config()

    message = str(exc_info.value)
    assert "Missing required Crisp configuration" in message
    for name in REQUIRED_CRISP_ENV_VARS:
        assert name in message


@pytest.mark.parametrize("name", REQUIRED_CRISP_ENV_VARS)
def test_load_config_rejects_each_missing_or_blank_required_var(monkeypatch, name):
    clear_mcp_auth_env(monkeypatch)
    monkeypatch.delenv("CRISP_ENV", raising=False)
    monkeypatch.delenv("CRISP_ENV_FILE", raising=False)
    set_required_crisp_env(monkeypatch)
    monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValueError, match=name):
        load_config()

    set_required_crisp_env(monkeypatch)
    monkeypatch.setenv(name, "  ")

    with pytest.raises(ValueError, match=name):
        load_config()


def test_load_config_reads_environment(monkeypatch):
    clear_mcp_auth_env(monkeypatch)
    set_required_crisp_env(monkeypatch)
    monkeypatch.setenv("CRISP_API_BASE_URL", "https://example.test/crisp")
    monkeypatch.setenv("CRISP_TIMEOUT_SECONDS", "2.5")
    monkeypatch.setenv("CRISP_ALLOW_WRITES", "true")
    monkeypatch.setenv("CRISP_ALLOW_DESTRUCTIVE", "1")

    config = load_config()

    assert config == CrispConfig(
        token_id="token-id",
        token_key="token-key",
        website_id="website-id",
        api_base_url="https://example.test/crisp",
        timeout_seconds=2.5,
        allow_writes=True,
        allow_destructive=True,
    )
    assert config.has_credentials is True


def test_load_config_ignores_bearer_token_when_auth_mode_off(monkeypatch):
    set_required_crisp_env(monkeypatch)
    monkeypatch.setenv("CRISP_MCP_AUTH_MODE", "off")
    monkeypatch.setenv("CRISP_MCP_BEARER_TOKEN", "test-token")
    monkeypatch.delenv("CRISP_MCP_AUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP", raising=False)
    monkeypatch.delenv("CRISP_ENV_FILE", raising=False)

    config = load_config()

    assert config.mcp_auth == MCPAuthConfig(mode="off", bearer_token=None)


def test_load_config_reads_default_local_dotenv(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    clear_required_crisp_env(monkeypatch)
    monkeypatch.delenv("CRISP_ENV", raising=False)
    monkeypatch.delenv("CRISP_ENV_FILE", raising=False)
    tmp_path.joinpath(".env.local").write_text(
        "\n".join(
            [
                "CRISP_TOKEN_ID=local-id",
                "CRISP_TOKEN_KEY=local-key",
                "CRISP_WEBSITE_ID=local-website",
            ]
        )
    )

    config = load_config()

    assert config.token_id == "local-id"
    assert config.token_key == "local-key"
    assert config.website_id == "local-website"
    assert config.environment == "local"
    assert config.env_file == str(tmp_path / ".env.local")


def test_load_config_selects_named_environment_file(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    clear_required_crisp_env(monkeypatch)
    monkeypatch.setenv("CRISP_ENV", "staging")
    monkeypatch.delenv("CRISP_ENV_FILE", raising=False)
    tmp_path.joinpath(".env.local").write_text("CRISP_TOKEN_ID=local-id\n")
    tmp_path.joinpath(".env.staging").write_text(
        "\n".join(
            [
                "CRISP_TOKEN_ID=staging-id",
                "CRISP_TOKEN_KEY=staging-key",
                "CRISP_WEBSITE_ID=staging-website",
            ]
        )
    )

    config = load_config()

    assert config.token_id == "staging-id"
    assert config.token_key == "staging-key"
    assert config.website_id == "staging-website"
    assert config.environment == "staging"
    assert config.env_file == str(tmp_path / ".env.staging")


def test_load_config_os_environment_overrides_dotenv(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    clear_required_crisp_env(monkeypatch)
    monkeypatch.setenv("CRISP_ENV", "production")
    monkeypatch.setenv("CRISP_TOKEN_KEY", "shell-key")
    monkeypatch.delenv("CRISP_ENV_FILE", raising=False)
    tmp_path.joinpath(".env.production").write_text(
        "\n".join(
            [
                "CRISP_TOKEN_ID=production-id",
                "CRISP_TOKEN_KEY=file-key",
                "CRISP_WEBSITE_ID=production-website",
            ]
        )
    )

    config = load_config()

    assert config.token_id == "production-id"
    assert config.token_key == "shell-key"
    assert config.website_id == "production-website"


def test_load_config_rejects_unknown_environment(monkeypatch):
    set_required_crisp_env(monkeypatch)
    monkeypatch.setenv("CRISP_ENV", "qa")
    monkeypatch.delenv("CRISP_ENV_FILE", raising=False)

    try:
        load_config()
    except ValueError as exc:
        assert "CRISP_ENV" in str(exc)
        assert "local, staging, production" in str(exc)
    else:
        raise AssertionError("expected invalid CRISP_ENV to fail")


def test_load_config_reads_shared_bearer_auth(monkeypatch):
    set_required_crisp_env(monkeypatch)
    monkeypatch.setenv("CRISP_MCP_AUTH_MODE", "shared-bearer")
    monkeypatch.setenv("CRISP_MCP_BEARER_TOKEN", "test-token")
    monkeypatch.setenv("CRISP_MCP_AUTH_CLIENT_ID", "agent-client")
    monkeypatch.setenv("CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP", "false")
    monkeypatch.delenv("CRISP_ENV_FILE", raising=False)

    config = load_config()

    assert config.mcp_auth == MCPAuthConfig(
        mode="shared-bearer",
        bearer_token="test-token",
        client_id="agent-client",
        allow_unauthenticated_http=False,
    )


def test_load_config_rejects_unknown_mcp_auth_mode(monkeypatch):
    set_required_crisp_env(monkeypatch)
    monkeypatch.setenv("CRISP_MCP_AUTH_MODE", "cloudflare-access")
    monkeypatch.delenv("CRISP_ENV_FILE", raising=False)

    with pytest.raises(ValueError, match="CRISP_MCP_AUTH_MODE"):
        load_config()


def test_load_config_rejects_shared_bearer_without_token(monkeypatch):
    set_required_crisp_env(monkeypatch)
    monkeypatch.setenv("CRISP_MCP_AUTH_MODE", "shared-bearer")
    monkeypatch.delenv("CRISP_MCP_BEARER_TOKEN", raising=False)
    monkeypatch.delenv("CRISP_ENV_FILE", raising=False)

    with pytest.raises(ValueError, match="CRISP_MCP_BEARER_TOKEN"):
        load_config()


def test_validate_http_auth_policy_allows_stdio_without_auth():
    config = CrispConfig(
        token_id="token-id",
        token_key="token-key",
        website_id="website-id",
        mcp_auth=MCPAuthConfig(mode="off"),
    )

    validate_http_auth_policy(config, "stdio")


def test_validate_http_auth_policy_rejects_http_without_auth():
    config = CrispConfig(
        token_id="token-id",
        token_key="token-key",
        website_id="website-id",
        mcp_auth=MCPAuthConfig(mode="off"),
    )

    with pytest.raises(ValueError, match="CRISP_MCP_AUTH_MODE=shared-bearer"):
        validate_http_auth_policy(config, "streamable-http")


def test_validate_http_auth_policy_allows_http_with_shared_bearer_auth():
    config = CrispConfig(
        token_id="token-id",
        token_key="token-key",
        website_id="website-id",
        mcp_auth=MCPAuthConfig(
            mode="shared-bearer",
            bearer_token="test-token",
        )
    )

    validate_http_auth_policy(config, "streamable-http")


def test_validate_http_auth_policy_allows_explicit_local_http_bypass():
    config = CrispConfig(
        token_id="token-id",
        token_key="token-key",
        website_id="website-id",
        mcp_auth=MCPAuthConfig(
            mode="off",
            allow_unauthenticated_http=True,
        )
    )

    validate_http_auth_policy(config, "streamable-http")
