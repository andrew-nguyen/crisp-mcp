from crisp_mcp import cli


def test_cli_passes_selected_env_to_config(monkeypatch):
    captured = {}

    def fake_load_config(*, env_name=None):
        captured["env_name"] = env_name
        return object()

    class FakeServer:
        def run(self, *, transport):
            captured["transport"] = transport

    monkeypatch.setattr(cli, "load_config", fake_load_config)
    monkeypatch.setattr(cli, "create_server", lambda config: FakeServer())

    exit_code = cli.main(["--env", "staging"])

    assert exit_code == 0
    assert captured == {"env_name": "staging", "transport": "stdio"}


def test_cli_passes_http_transport_options(monkeypatch):
    captured = {}

    def fake_load_config(*, env_name=None):
        captured["env_name"] = env_name

        class FakeAuth:
            is_enabled = True
            allow_unauthenticated_http = False

        class FakeConfig:
            mcp_auth = FakeAuth()

        return FakeConfig()

    class FakeServer:
        def run(self, **kwargs):
            captured["run_kwargs"] = kwargs

    monkeypatch.setattr(cli, "load_config", fake_load_config)
    monkeypatch.setattr(cli, "create_server", lambda config: FakeServer())

    exit_code = cli.main(
        [
            "--transport",
            "streamable-http",
            "--host",
            "127.0.0.1",
            "--port",
            "8300",
            "--path",
            "/mcp",
        ]
    )

    assert exit_code == 0
    assert captured == {
        "env_name": None,
        "run_kwargs": {
            "transport": "streamable-http",
            "host": "127.0.0.1",
            "port": 8300,
            "path": "/mcp",
        },
    }


def test_cli_rejects_http_transport_without_auth(monkeypatch, capsys):
    def fake_load_config(*, env_name=None):
        class FakeAuth:
            is_enabled = False
            allow_unauthenticated_http = False

        class FakeConfig:
            mcp_auth = FakeAuth()

        return FakeConfig()

    monkeypatch.setattr(cli, "load_config", fake_load_config)
    monkeypatch.setattr(
        cli,
        "create_server",
        lambda config: (_ for _ in ()).throw(
            AssertionError("server should not be created")
        ),
    )

    exit_code = cli.main(["--transport", "streamable-http"])

    assert exit_code == 2
    assert "CRISP_MCP_AUTH_MODE=shared-bearer" in capsys.readouterr().err


def test_cli_allows_explicit_local_http_bypass(monkeypatch):
    captured = {}

    def fake_load_config(*, env_name=None):
        class FakeAuth:
            is_enabled = False
            allow_unauthenticated_http = True

        class FakeConfig:
            mcp_auth = FakeAuth()

        return FakeConfig()

    class FakeServer:
        def run(self, **kwargs):
            captured["run_kwargs"] = kwargs

    monkeypatch.setattr(cli, "load_config", fake_load_config)
    monkeypatch.setattr(cli, "create_server", lambda config: FakeServer())

    exit_code = cli.main(["--transport", "streamable-http"])

    assert exit_code == 0
    assert captured == {"run_kwargs": {"transport": "streamable-http"}}
