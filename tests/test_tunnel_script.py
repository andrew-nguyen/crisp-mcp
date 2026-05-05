from __future__ import annotations

import os
import subprocess
import json
import base64
from pathlib import Path
from textwrap import dedent


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "crisp-mcp-tunnel.sh"
FAKE_ZONE_ID = "fake-neatly-zone"


def run_script(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    command_env = os.environ.copy()
    if env is not None:
        command_env.update(env)

    return subprocess.run(
        [str(SCRIPT), *args],
        cwd=REPO_ROOT,
        env=command_env,
        check=False,
        text=True,
        capture_output=True,
    )


def origin_cert_token(zone_id: str = FAKE_ZONE_ID) -> str:
    token_payload = json.dumps(
        {
            "zoneID": zone_id,
            "accountID": "fake-account",
            "apiToken": "fake-token",
        }
    ).encode()
    token = base64.b64encode(token_payload).decode()
    return f"-----BEGIN ARGO TUNNEL TOKEN-----\n{token}\n-----END ARGO TUNNEL TOKEN-----\n"


def fake_path(tmp_path: Path) -> str:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("cloudflared", "uv"):
        executable = bin_dir / name
        executable.write_text("#!/usr/bin/env bash\nexit 0\n")
        executable.chmod(0o755)
    return f"{bin_dir}{os.pathsep}{os.environ['PATH']}"


def fake_cloudflared_path(tmp_path: Path) -> tuple[str, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log_file = tmp_path / "cloudflared.log"
    state_file = tmp_path / "tunnel-created"
    cloudflared = bin_dir / "cloudflared"
    cloudflared.write_text(
        dedent(
            f"""\
            #!/usr/bin/env bash
            set -euo pipefail

            printf '%s\\n' "$*" >> "{log_file}"

            if [[ "$*" == tunnel\\ --origincert\\ *\\ list\\ --name\\ crisp-mcp-dev\\ --output\\ json ]]; then
              if [[ "${{FAKE_CLOUDFLARED_LIST_FAIL:-false}}" == "true" ]]; then
                printf 'list failed\\n' >&2
                exit 7
              fi
              if [[ -f "{state_file}" ]]; then
                printf '[{{"id":"22222222-2222-2222-2222-222222222222","name":"crisp-mcp-dev"}}]\\n'
              else
                printf '%s\\n' "${{FAKE_CLOUDFLARED_LIST_JSON:-[]}}"
              fi
            elif [[ "$*" == tunnel\\ --origincert\\ *\\ create\\ crisp-mcp-dev ]]; then
              touch "{state_file}"
              printf 'Created tunnel crisp-mcp-dev with id 22222222-2222-2222-2222-222222222222\\n'
            elif [[ "$*" == tunnel\\ --origincert\\ *\\ route\\ dns* ]]; then
              printf '%s\\n' "${{FAKE_CLOUDFLARED_ROUTE_OUTPUT:-DNS route created}}"
            elif [[ "$*" == tunnel\\ --origincert\\ *\\ --config* ]]; then
              printf 'Ingress command ok\\n'
            else
              printf 'unexpected cloudflared invocation: %s\\n' "$*" >&2
              exit 2
            fi
            """
        )
    )
    cloudflared.chmod(0o755)

    uv = bin_dir / "uv"
    uv.write_text("#!/usr/bin/env bash\nexit 0\n")
    uv.chmod(0o755)

    return f"{bin_dir}{os.pathsep}{os.environ['PATH']}", log_file


def fake_runtime_path(tmp_path: Path) -> tuple[str, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log_file = tmp_path / "runtime.log"

    cloudflared = bin_dir / "cloudflared"
    cloudflared.write_text(
        dedent(
            f"""\
            #!/usr/bin/env bash
            set -euo pipefail

            printf 'cloudflared %s\\n' "$*" >> "{log_file}"
            exit 0
            """
        )
    )
    cloudflared.chmod(0o755)

    uv = bin_dir / "uv"
    uv.write_text(
        dedent(
            f"""\
            #!/usr/bin/env bash
            set -euo pipefail

            printf 'uv %s\\n' "$*" >> "{log_file}"
            exit 0
            """
        )
    )
    uv.chmod(0o755)

    python = bin_dir / "python"
    python.write_text(
        dedent(
            f"""\
            #!/usr/bin/env bash
            set -euo pipefail

            if [[ -n "${{ORIGIN_WAIT_URL:-}}" ]]; then
              printf 'wait %s\\n' "${{ORIGIN_WAIT_URL}}" >> "{log_file}"
            fi
            exit 0
            """
        )
    )
    python.chmod(0o755)

    return f"{bin_dir}{os.pathsep}{os.environ['PATH']}", log_file


def cloudflared_home(tmp_path: Path, tunnel_uuid: str) -> Path:
    home = tmp_path / "home"
    cloudflared_dir = home / ".cloudflared"
    cloudflared_dir.mkdir(parents=True)
    (cloudflared_dir / "cert.pem").write_text("fake cert\n")
    (cloudflared_dir / "cert-neatlyhealth-app.pem").write_text(origin_cert_token())
    (cloudflared_dir / f"{tunnel_uuid}.json").write_text("{}\n")
    return home


def setup_env(
    *,
    path: str,
    home: Path,
    config_file: Path,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    env = {
        "PATH": path,
        "HOME": str(home),
        "CRISP_MCP_CONFIG": str(config_file),
        "CRISP_MCP_ZONE_ID": FAKE_ZONE_ID,
    }
    if extra is not None:
        env.update(extra)
    return env


def local_auth_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {
        "CRISP_MCP_AUTH_MODE": "shared-bearer",
        "CRISP_MCP_BEARER_TOKEN": "test-token",
    }
    if extra is not None:
        env.update(extra)
    return env


def test_help_documents_defaults_and_options():
    result = run_script("help")

    assert result.returncode == 0
    assert "crisp-mcp-dev.neatlyhealth.app" in result.stdout
    assert "crisp-mcp-dev" in result.stdout
    assert "--origin-service URL" in result.stdout
    assert "--skip-server" in result.stdout
    assert "CRISP_MCP_TRANSPORT" in result.stdout
    assert "CRISP_MCP_AUTH_MODE" in result.stdout
    assert "  status" not in result.stdout
    assert result.stderr == ""


def test_status_is_unknown_command():
    result = run_script("status")

    assert result.returncode == 1
    assert "unknown command: status" in result.stderr


def test_dry_run_renders_default_config_and_commands(tmp_path):
    home = tmp_path / "home"
    result = run_script(
        "dry-run",
        env={
            "HOME": str(home),
            "PATH": fake_path(tmp_path),
        },
    )

    assert result.returncode == 0
    assert "Tunnel name: crisp-mcp-dev" in result.stdout
    assert "Remote MCP URL: https://crisp-mcp-dev.neatlyhealth.app/mcp" in result.stdout
    assert "Origin service: http://127.0.0.1:8300" in result.stdout
    assert "Config path: .cloudflared/crisp-mcp-dev.yml" in result.stdout
    assert f"Origin cert: {home}/.cloudflared/cert-neatlyhealth-app.pem" in result.stdout
    assert "Expected zone: neatlyhealth.app" in result.stdout
    assert "Local MCP auth: not configured" in result.stdout
    assert "Run preflight: blocked" in result.stdout
    assert (
        f"cloudflared tunnel --origincert {home}/.cloudflared/cert-neatlyhealth-app.pem "
        "list --name crisp-mcp-dev --output json"
    ) in result.stdout
    assert "--transport streamable-http" in result.stdout
    assert "--path /mcp" in result.stdout
    assert "hostname: crisp-mcp-dev.neatlyhealth.app" in result.stdout
    assert "service: http://127.0.0.1:8300" in result.stdout
    assert "No Cloudflare commands were executed." in result.stdout
    assert result.stderr == ""


def test_dry_run_reports_auth_ready_without_printing_token(tmp_path):
    result = run_script(
        "dry-run",
        env=local_auth_env({"PATH": fake_path(tmp_path)}),
    )

    assert result.returncode == 0
    assert "Local MCP auth: configured (shared-bearer)" in result.stdout
    assert "Run preflight: ready" in result.stdout
    assert "test-token" not in result.stdout
    assert "test-token" not in result.stderr


def test_dry_run_accepts_origin_cert_override(tmp_path):
    origin_cert = tmp_path / "cert-terminalballistics.pem"

    result = run_script(
        "dry-run",
        env={
            "CRISP_MCP_ORIGINCERT": str(origin_cert),
            "PATH": fake_path(tmp_path),
        },
    )

    assert result.returncode == 0
    assert f"Origin cert: {origin_cert}" in result.stdout
    assert (
        f"cloudflared tunnel --origincert {origin_cert} "
        "list --name crisp-mcp-dev --output json"
    ) in result.stdout


def test_dry_run_accepts_origin_service_override(tmp_path):
    result = run_script(
        "dry-run",
        "--origin-service",
        "http://127.0.0.1:8123",
        env={"PATH": fake_path(tmp_path)},
    )

    assert result.returncode == 0
    assert "Origin service: http://127.0.0.1:8123" in result.stdout
    assert "service: http://127.0.0.1:8123" in result.stdout


def test_dry_run_rejects_relative_origin_service(tmp_path):
    result = run_script(
        "dry-run",
        "--origin-service",
        "127.0.0.1:8123",
        env={"PATH": fake_path(tmp_path)},
    )

    assert result.returncode == 1
    assert "absolute http:// or https:// URL" in result.stderr


def test_setup_reuses_existing_tunnel_and_writes_config(tmp_path):
    path, log_file = fake_cloudflared_path(tmp_path)
    tunnel_uuid = "11111111-1111-1111-1111-111111111111"
    home = cloudflared_home(tmp_path, tunnel_uuid)
    config_file = tmp_path / "cloudflared.yml"

    result = run_script(
        "setup",
        "--origin-service",
        "http://127.0.0.1:8123",
        env=setup_env(
            path=path,
            home=home,
            config_file=config_file,
            extra={
                "FAKE_CLOUDFLARED_LIST_JSON": (
                    f'[{{"id":"{tunnel_uuid}","name":"crisp-mcp-dev"}}]'
                ),
            },
        ),
    )

    assert result.returncode == 0, result.stderr
    assert "Cloudflare Tunnel setup complete." in result.stdout
    assert f"Tunnel UUID: {tunnel_uuid}" in result.stdout
    assert config_file.read_text() == (
        f"tunnel: {tunnel_uuid}\n"
        f"credentials-file: {home}/.cloudflared/{tunnel_uuid}.json\n"
        "\n"
        "ingress:\n"
        "  - hostname: crisp-mcp-dev.neatlyhealth.app\n"
        "    service: http://127.0.0.1:8123\n"
        "  - service: http_status:404\n"
    )
    log = log_file.read_text()
    assert (
        f"tunnel --origincert {home}/.cloudflared/cert-neatlyhealth-app.pem "
        "list --name crisp-mcp-dev --output json"
    ) in log
    assert "tunnel --origincert" in log
    assert "create crisp-mcp-dev" not in log
    assert (
        f"tunnel --origincert {home}/.cloudflared/cert-neatlyhealth-app.pem "
        "route dns crisp-mcp-dev crisp-mcp-dev.neatlyhealth.app"
    ) in log
    assert (
        f"tunnel --origincert {home}/.cloudflared/cert-neatlyhealth-app.pem "
        f"--config {config_file} ingress validate"
    ) in log
    assert (
        f"tunnel --origincert {home}/.cloudflared/cert-neatlyhealth-app.pem "
        f"--config {config_file} ingress rule "
        "https://crisp-mcp-dev.neatlyhealth.app/mcp"
    ) in log


def test_setup_treats_cloudflared_zero_deleted_at_as_active(tmp_path):
    path, _log_file = fake_cloudflared_path(tmp_path)
    tunnel_uuid = "11111111-1111-1111-1111-111111111111"
    home = cloudflared_home(tmp_path, tunnel_uuid)
    config_file = tmp_path / "cloudflared.yml"

    result = run_script(
        "setup",
        env=setup_env(
            path=path,
            home=home,
            config_file=config_file,
            extra={
                "FAKE_CLOUDFLARED_LIST_JSON": json.dumps(
                    [
                        {
                            "id": tunnel_uuid,
                            "name": "crisp-mcp-dev",
                            "deleted_at": "0001-01-01T00:00:00Z",
                        }
                    ]
                ),
            },
        ),
    )

    assert result.returncode == 0, result.stderr
    assert f"Tunnel UUID: {tunnel_uuid}" in result.stdout
    assert f"tunnel: {tunnel_uuid}" in config_file.read_text()


def test_setup_creates_missing_tunnel(tmp_path):
    path, log_file = fake_cloudflared_path(tmp_path)
    tunnel_uuid = "22222222-2222-2222-2222-222222222222"
    home = cloudflared_home(tmp_path, tunnel_uuid)
    config_file = tmp_path / "cloudflared.yml"

    result = run_script(
        "setup",
        env=setup_env(path=path, home=home, config_file=config_file),
    )

    assert result.returncode == 0, result.stderr
    assert f"Tunnel UUID: {tunnel_uuid}" in result.stdout
    assert f"tunnel: {tunnel_uuid}" in config_file.read_text()
    log = log_file.read_text()
    assert (
        f"tunnel --origincert {home}/.cloudflared/cert-neatlyhealth-app.pem "
        "create crisp-mcp-dev"
    ) in log


def test_setup_requires_cloudflare_login(tmp_path):
    path, _log_file = fake_cloudflared_path(tmp_path)

    result = run_script(
        "setup",
        env={
            "PATH": path,
            "HOME": str(tmp_path / "home"),
            "CRISP_MCP_CONFIG": str(tmp_path / "cloudflared.yml"),
            "CRISP_MCP_ZONE_ID": FAKE_ZONE_ID,
        },
    )

    assert result.returncode == 1
    assert "cloudflared tunnel login" in result.stderr


def test_setup_stops_when_tunnel_discovery_fails(tmp_path):
    path, log_file = fake_cloudflared_path(tmp_path)
    tunnel_uuid = "11111111-1111-1111-1111-111111111111"
    home = cloudflared_home(tmp_path, tunnel_uuid)
    config_file = tmp_path / "cloudflared.yml"

    result = run_script(
        "setup",
        env=setup_env(
            path=path,
            home=home,
            config_file=config_file,
            extra={"FAKE_CLOUDFLARED_LIST_FAIL": "true"},
        ),
    )

    assert result.returncode == 1
    assert not config_file.exists()
    log = log_file.read_text()
    assert (
        f"tunnel --origincert {home}/.cloudflared/cert-neatlyhealth-app.pem "
        "list --name crisp-mcp-dev --output json"
    ) in log
    assert "create crisp-mcp-dev" not in log


def test_setup_rejects_dns_route_to_unexpected_hostname(tmp_path):
    path, _log_file = fake_cloudflared_path(tmp_path)
    tunnel_uuid = "11111111-1111-1111-1111-111111111111"
    home = cloudflared_home(tmp_path, tunnel_uuid)
    config_file = tmp_path / "cloudflared.yml"

    result = run_script(
        "setup",
        env=setup_env(
            path=path,
            home=home,
            config_file=config_file,
            extra={
                "FAKE_CLOUDFLARED_LIST_JSON": (
                    f'[{{"id":"{tunnel_uuid}","name":"crisp-mcp-dev"}}]'
                ),
                "FAKE_CLOUDFLARED_ROUTE_OUTPUT": (
                    "2026-05-05T17:40:14Z INF Added CNAME "
                    "crisp-mcp-dev.neatlyhealth.app.terminalballistics.ai "
                    "which will route to this tunnel"
                ),
            },
        ),
    )

    assert result.returncode == 1
    assert "unexpected DNS route hostname" in result.stderr
    assert not config_file.exists()


def test_setup_rejects_existing_dns_route_to_unexpected_hostname(tmp_path):
    path, _log_file = fake_cloudflared_path(tmp_path)
    tunnel_uuid = "11111111-1111-1111-1111-111111111111"
    home = cloudflared_home(tmp_path, tunnel_uuid)
    config_file = tmp_path / "cloudflared.yml"

    result = run_script(
        "setup",
        env=setup_env(
            path=path,
            home=home,
            config_file=config_file,
            extra={
                "FAKE_CLOUDFLARED_LIST_JSON": (
                    f'[{{"id":"{tunnel_uuid}","name":"crisp-mcp-dev"}}]'
                ),
                "FAKE_CLOUDFLARED_ROUTE_OUTPUT": (
                    "2026-05-05T17:41:25Z INF "
                    "crisp-mcp-dev.neatlyhealth.app.terminalballistics.ai "
                    "is already configured to route to your tunnel"
                ),
            },
        ),
    )

    assert result.returncode == 1
    assert "unexpected DNS route hostname" in result.stderr
    assert not config_file.exists()


def test_setup_stops_before_cloudflare_when_origin_cert_zone_id_mismatches(tmp_path):
    path, log_file = fake_cloudflared_path(tmp_path)
    tunnel_uuid = "11111111-1111-1111-1111-111111111111"
    home = cloudflared_home(tmp_path, tunnel_uuid)
    config_file = tmp_path / "cloudflared.yml"
    (home / ".cloudflared" / "cert-neatlyhealth-app.pem").write_text(
        origin_cert_token("wrong-zone")
    )

    result = run_script(
        "setup",
        env=setup_env(path=path, home=home, config_file=config_file),
    )

    assert result.returncode == 1
    assert "origin certificate zone mismatch" in result.stderr
    assert not config_file.exists()
    assert not log_file.exists()


def test_server_runs_fastmcp_streamable_http_with_defaults(tmp_path):
    path, log_file = fake_runtime_path(tmp_path)

    result = run_script("server", env=local_auth_env({"PATH": path}))

    assert result.returncode == 0, result.stderr
    assert (
        "uv run python -m crisp_mcp "
        "--transport streamable-http --host 127.0.0.1 --port 8300 --path /mcp"
    ) in log_file.read_text()


def test_server_requires_local_bearer_auth(tmp_path):
    path, _log_file = fake_runtime_path(tmp_path)

    result = run_script("server", env={"PATH": path})

    assert result.returncode == 1
    assert "CRISP_MCP_AUTH_MODE=shared-bearer" in result.stderr


def test_server_rejects_unsafe_bind_without_override(tmp_path):
    path, _log_file = fake_runtime_path(tmp_path)

    result = run_script(
        "server",
        env=local_auth_env(
            {
                "PATH": path,
                "CRISP_MCP_BIND": "0.0.0.0",
            }
        ),
    )

    assert result.returncode == 1
    assert "CRISP_MCP_BIND must be loopback" in result.stderr


def test_server_allows_unsafe_bind_with_standalone_override(tmp_path):
    path, log_file = fake_runtime_path(tmp_path)

    result = run_script(
        "server",
        env=local_auth_env(
            {
                "PATH": path,
                "CRISP_MCP_BIND": "0.0.0.0",
                "CRISP_MCP_ALLOW_UNSAFE_BIND": "true",
            }
        ),
    )

    assert result.returncode == 0, result.stderr
    assert "--host 0.0.0.0" in log_file.read_text()


def test_run_requires_local_bearer_auth(tmp_path):
    path, _log_file = fake_runtime_path(tmp_path)
    home = tmp_path / "home"
    config_file = tmp_path / "cloudflared.yml"
    config_file.write_text("tunnel: fake-tunnel\n")

    result = run_script(
        "run",
        env={
            "PATH": path,
            "HOME": str(home),
            "CRISP_MCP_CONFIG": str(config_file),
        },
    )

    assert result.returncode == 1
    assert "CRISP_MCP_AUTH_MODE=shared-bearer" in result.stderr


def test_run_rejects_unsafe_bind_for_tunnel(tmp_path):
    path, _log_file = fake_runtime_path(tmp_path)
    home = tmp_path / "home"
    config_file = tmp_path / "cloudflared.yml"
    config_file.write_text("tunnel: fake-tunnel\n")

    result = run_script(
        "run",
        env=local_auth_env(
            {
                "PATH": path,
                "HOME": str(home),
                "CRISP_MCP_CONFIG": str(config_file),
                "CRISP_MCP_BIND": "0.0.0.0",
            }
        ),
    )

    assert result.returncode == 1
    assert "CRISP_MCP_BIND must stay loopback" in result.stderr


def test_run_rejects_unauthenticated_http_bypass(tmp_path):
    path, _log_file = fake_runtime_path(tmp_path)
    home = tmp_path / "home"
    config_file = tmp_path / "cloudflared.yml"
    config_file.write_text("tunnel: fake-tunnel\n")

    result = run_script(
        "run",
        env=local_auth_env(
            {
                "PATH": path,
                "HOME": str(home),
                "CRISP_MCP_CONFIG": str(config_file),
                "CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP": "true",
            }
        ),
    )

    assert result.returncode == 1
    assert "CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP" in result.stderr


def test_tunnel_runs_cloudflared_with_generated_config(tmp_path):
    path, log_file = fake_runtime_path(tmp_path)
    home = tmp_path / "home"
    config_file = tmp_path / "cloudflared.yml"
    config_file.write_text("tunnel: fake-tunnel\n")

    result = run_script(
        "tunnel",
        env={
            "PATH": path,
            "HOME": str(home),
            "CRISP_MCP_CONFIG": str(config_file),
        },
    )

    assert result.returncode == 0, result.stderr
    assert (
        f"cloudflared tunnel --origincert {home}/.cloudflared/cert-neatlyhealth-app.pem "
        f"--config {config_file} run crisp-mcp-dev"
    ) in log_file.read_text()


def test_run_with_skip_server_waits_for_origin_override_and_runs_tunnel(tmp_path):
    path, log_file = fake_runtime_path(tmp_path)
    home = tmp_path / "home"
    config_file = tmp_path / "cloudflared.yml"
    config_file.write_text(
        "tunnel: fake-tunnel\n"
        "ingress:\n"
        "  - hostname: crisp-mcp-dev.neatlyhealth.app\n"
        "    service: http://127.0.0.1:8123\n"
        "  - service: http_status:404\n"
    )

    result = run_script(
        "run",
        "--origin-service",
        "http://127.0.0.1:8123",
        "--skip-server",
        env=local_auth_env(
            {
                "PATH": path,
                "HOME": str(home),
                "CRISP_MCP_CONFIG": str(config_file),
            }
        ),
    )

    assert result.returncode == 0, result.stderr
    log = log_file.read_text()
    assert "wait http://127.0.0.1:8123" in log
    assert "uv run python -m crisp_mcp" not in log
    assert (
        f"cloudflared tunnel --origincert {home}/.cloudflared/cert-neatlyhealth-app.pem "
        f"--config {config_file} run crisp-mcp-dev"
    ) in log


def test_run_warns_when_origin_override_keeps_default_server(tmp_path):
    path, log_file = fake_runtime_path(tmp_path)
    home = tmp_path / "home"
    config_file = tmp_path / "cloudflared.yml"
    config_file.write_text("tunnel: fake-tunnel\n")

    result = run_script(
        "run",
        "--origin-service",
        "http://127.0.0.1:8123",
        env=local_auth_env(
            {
                "PATH": path,
                "HOME": str(home),
                "CRISP_MCP_CONFIG": str(config_file),
            }
        ),
    )

    assert result.returncode == 0, result.stderr
    assert "will still start FastMCP on http://127.0.0.1:8300/mcp" in result.stderr
    assert "cloudflared will route to http://127.0.0.1:8123" in result.stderr
    log = log_file.read_text()
    assert (
        "uv run python -m crisp_mcp "
        "--transport streamable-http --host 127.0.0.1 --port 8300 --path /mcp"
    ) in log
    assert "wait http://127.0.0.1:8123" in log
