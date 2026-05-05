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
