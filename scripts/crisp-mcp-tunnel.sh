#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

: "${CRISP_MCP_TUNNEL_NAME:=crisp-mcp-dev}"
: "${CRISP_MCP_HOSTNAME:=crisp-mcp-dev.neatlyhealth.app}"
: "${CRISP_MCP_BIND:=127.0.0.1}"
: "${CRISP_MCP_PORT:=8300}"
: "${CRISP_MCP_PATH:=/mcp}"
: "${CRISP_MCP_TRANSPORT:=streamable-http}"
: "${CRISP_MCP_CONFIG:=.cloudflared/${CRISP_MCP_TUNNEL_NAME}.yml}"
: "${CRISP_MCP_OVERWRITE_DNS:=false}"
: "${CRISP_MCP_SKIP_SERVER:=false}"
: "${CRISP_MCP_ALLOW_UNSAFE_BIND:=false}"
: "${CRISP_MCP_ORIGINCERT:=${TUNNEL_ORIGIN_CERT:-${HOME}/.cloudflared/cert-neatlyhealth-app.pem}}"
: "${CRISP_MCP_ZONE_NAME:=neatlyhealth.app}"
: "${CRISP_MCP_ZONE_ID:=}"

DEFAULT_ORIGIN_SERVICE="http://${CRISP_MCP_BIND}:${CRISP_MCP_PORT}"
ORIGIN_SERVICE="${CRISP_MCP_ORIGIN_SERVICE:-${DEFAULT_ORIGIN_SERVICE}}"
SKIP_SERVER="${CRISP_MCP_SKIP_SERVER}"
RESOLVED_TUNNEL_UUID=""
SERVER_PID=""
TUNNEL_PID=""

usage() {
  cat <<USAGE
Usage: scripts/crisp-mcp-tunnel.sh <command> [options]

Commands:
  help       Show this help text.
  dry-run    Print resolved defaults, generated config, and commands without contacting Cloudflare.
  setup      Create or reuse the named Cloudflare Tunnel, route DNS, and write local config.
  run        Start the local FastMCP server and Cloudflare Tunnel.
  server     Start only the local FastMCP HTTP server.
  tunnel     Run only cloudflared using the generated config.
  status     Show tunnel defaults and cloudflared tunnel info.

Options:
  --origin-service URL   Cloudflared ingress origin service.
                         Default: http://${CRISP_MCP_BIND}:${CRISP_MCP_PORT}
  --skip-server          Do not start the local FastMCP server for run/dry-run.

Environment:
  CRISP_MCP_TUNNEL_NAME      Default: crisp-mcp-dev
  CRISP_MCP_HOSTNAME         Default: crisp-mcp-dev.neatlyhealth.app
  CRISP_MCP_BIND             Default: 127.0.0.1
  CRISP_MCP_PORT             Default: 8300
  CRISP_MCP_PATH             Default: /mcp
  CRISP_MCP_TRANSPORT        Default: streamable-http
  CRISP_MCP_AUTH_MODE        Required for server/run: shared-bearer
  CRISP_MCP_BEARER_TOKEN     Required for server/run; never printed.
  CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP
                              Must stay false for tunnel usage.
  CRISP_MCP_ALLOW_UNSAFE_BIND
                              Optional unsafe standalone server override only.
  CRISP_MCP_ORIGIN_SERVICE   Default: http://\${CRISP_MCP_BIND}:\${CRISP_MCP_PORT}
  CRISP_MCP_CONFIG           Default: .cloudflared/\${CRISP_MCP_TUNNEL_NAME}.yml
  CRISP_MCP_OVERWRITE_DNS    Default: false
  CRISP_MCP_SKIP_SERVER      Default: false
  CRISP_MCP_ORIGINCERT       Default: \${HOME}/.cloudflared/cert-neatlyhealth-app.pem
                              Falls back to TUNNEL_ORIGIN_CERT when set.
  CRISP_MCP_ZONE_NAME        Default: neatlyhealth.app
  CRISP_MCP_ZONE_ID          Optional expected Cloudflare zone ID.

Remote MCP URL:
  https://${CRISP_MCP_HOSTNAME}${CRISP_MCP_PATH}

Prerequisites:
  cloudflared, uv, and python must be available on PATH.
  Local Cloudflare tunnel management requires:
    cloudflared tunnel login
USAGE
}

die() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

require_command() {
  local name="$1"

  command -v "$name" >/dev/null 2>&1 || die "required command not found: ${name}"
}

preflight_commands() {
  require_command cloudflared
  require_command uv
  require_command python
}

validate_origin_service() {
  case "${ORIGIN_SERVICE}" in
  http://* | https://*) ;;
  *) die "--origin-service must be an absolute http:// or https:// URL" ;;
  esac

  [[ "${ORIGIN_SERVICE}" != "http://" ]] || die "--origin-service is missing a host"
  [[ "${ORIGIN_SERVICE}" != "https://" ]] || die "--origin-service is missing a host"
  [[ ! "${ORIGIN_SERVICE}" =~ [[:space:]] ]] || die "--origin-service cannot contain whitespace"
}

is_true() {
  case "${1}" in
  true | TRUE | 1 | yes | YES) return 0 ;;
  *) return 1 ;;
  esac
}

is_loopback_bind() {
  case "${1}" in
  127.0.0.1 | localhost | ::1) return 0 ;;
  *) return 1 ;;
  esac
}

local_mcp_auth_configured() {
  [[ "${CRISP_MCP_AUTH_MODE:-}" == "shared-bearer" ]] && [[ -n "${CRISP_MCP_BEARER_TOKEN:-}" ]]
}

local_mcp_auth_status() {
  if local_mcp_auth_configured; then
    printf 'configured (shared-bearer)\n'
  else
    printf 'not configured\n'
  fi
}

run_preflight_status() {
  if ! local_mcp_auth_configured; then
    printf 'blocked (set CRISP_MCP_AUTH_MODE=shared-bearer and CRISP_MCP_BEARER_TOKEN)\n'
  elif is_true "${CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP:-false}"; then
    printf 'blocked (CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP must be false for tunnel usage)\n'
  elif ! is_loopback_bind "${CRISP_MCP_BIND}"; then
    printf 'blocked (CRISP_MCP_BIND must stay loopback for tunnel usage)\n'
  else
    printf 'ready\n'
  fi
}

require_local_mcp_auth() {
  [[ "${CRISP_MCP_AUTH_MODE:-}" == "shared-bearer" ]] || die "CRISP_MCP_AUTH_MODE=shared-bearer is required for HTTP MCP server startup"
  [[ -n "${CRISP_MCP_BEARER_TOKEN:-}" ]] || die "CRISP_MCP_BEARER_TOKEN is required for HTTP MCP server startup"
  ! is_true "${CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP:-false}" || die "CRISP_MCP_ALLOW_UNAUTHENTICATED_HTTP must be false for tunnel usage"
}

validate_standalone_server_policy() {
  require_local_mcp_auth

  if ! is_loopback_bind "${CRISP_MCP_BIND}" && ! is_true "${CRISP_MCP_ALLOW_UNSAFE_BIND}"; then
    die "CRISP_MCP_BIND must be loopback by default. Set CRISP_MCP_ALLOW_UNSAFE_BIND=true only for non-tunneled local experiments."
  fi
}

validate_tunnel_server_policy() {
  require_local_mcp_auth
  is_loopback_bind "${CRISP_MCP_BIND}" || die "CRISP_MCP_BIND must stay loopback for tunnel usage"
}

parse_options() {
  while (($# > 0)); do
    case "$1" in
    --origin-service)
      (($# >= 2)) || die "--origin-service requires a URL"
      ORIGIN_SERVICE="$2"
      shift 2
      ;;
    --origin-service=*)
      ORIGIN_SERVICE="${1#*=}"
      shift
      ;;
    --skip-server)
      SKIP_SERVER="true"
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      die "unknown option: $1"
      ;;
    esac
  done
}

config_file_path() {
  case "${CRISP_MCP_CONFIG}" in
  /*) printf '%s\n' "${CRISP_MCP_CONFIG}" ;;
  *) printf '%s/%s\n' "${REPO_ROOT}" "${CRISP_MCP_CONFIG}" ;;
  esac
}

render_config() {
  local tunnel_uuid="$1"

  cat <<CONFIG
tunnel: ${tunnel_uuid}
credentials-file: ${HOME}/.cloudflared/${tunnel_uuid}.json

ingress:
  - hostname: ${CRISP_MCP_HOSTNAME}
    service: ${ORIGIN_SERVICE}
  - service: http_status:404
CONFIG
}

print_server_command() {
  cat <<COMMAND
uv run python -m crisp_mcp \\
  --transport ${CRISP_MCP_TRANSPORT} \\
  --host ${CRISP_MCP_BIND} \\
  --port ${CRISP_MCP_PORT} \\
  --path ${CRISP_MCP_PATH}
COMMAND
}

server_url() {
  printf 'http://%s:%s%s\n' "${CRISP_MCP_BIND}" "${CRISP_MCP_PORT}" "${CRISP_MCP_PATH}"
}

print_dns_route_command() {
  if is_true "${CRISP_MCP_OVERWRITE_DNS}"; then
    printf 'cloudflared tunnel --origincert %s route dns --overwrite-dns %s %s\n' \
      "${CRISP_MCP_ORIGINCERT}" \
      "${CRISP_MCP_TUNNEL_NAME}" \
      "${CRISP_MCP_HOSTNAME}"
  else
    printf 'cloudflared tunnel --origincert %s route dns %s %s\n' \
      "${CRISP_MCP_ORIGINCERT}" \
      "${CRISP_MCP_TUNNEL_NAME}" \
      "${CRISP_MCP_HOSTNAME}"
  fi
}

dry_run() {
  preflight_commands
  validate_origin_service

  cat <<OUTPUT
Crisp MCP Cloudflare Tunnel dry run

Repository: ${REPO_ROOT}
Tunnel name: ${CRISP_MCP_TUNNEL_NAME}
Public hostname: ${CRISP_MCP_HOSTNAME}
MCP path: ${CRISP_MCP_PATH}
Remote MCP URL: https://${CRISP_MCP_HOSTNAME}${CRISP_MCP_PATH}
Local bind: ${CRISP_MCP_BIND}
Local port: ${CRISP_MCP_PORT}
MCP transport: ${CRISP_MCP_TRANSPORT}
Origin service: ${ORIGIN_SERVICE}
Config path: ${CRISP_MCP_CONFIG}
Origin cert: ${CRISP_MCP_ORIGINCERT}
Expected zone: ${CRISP_MCP_ZONE_NAME}
Skip server: ${SKIP_SERVER}
Overwrite DNS: ${CRISP_MCP_OVERWRITE_DNS}
Local MCP auth: $(local_mcp_auth_status)
Run preflight: $(run_preflight_status)

Preflight commands:
  cloudflared: $(command -v cloudflared)
  uv: $(command -v uv)
  python: $(command -v python)

Setup commands:
  cloudflared tunnel --origincert ${CRISP_MCP_ORIGINCERT} list --name ${CRISP_MCP_TUNNEL_NAME} --output json
  cloudflared tunnel --origincert ${CRISP_MCP_ORIGINCERT} create ${CRISP_MCP_TUNNEL_NAME}
  $(print_dns_route_command)
  cloudflared tunnel --origincert ${CRISP_MCP_ORIGINCERT} --config ${CRISP_MCP_CONFIG} ingress validate
  cloudflared tunnel --origincert ${CRISP_MCP_ORIGINCERT} --config ${CRISP_MCP_CONFIG} ingress rule https://${CRISP_MCP_HOSTNAME}${CRISP_MCP_PATH}

Server command:
$(print_server_command)

Tunnel command:
  cloudflared tunnel --origincert ${CRISP_MCP_ORIGINCERT} --config ${CRISP_MCP_CONFIG} run ${CRISP_MCP_TUNNEL_NAME}

Generated Cloudflare config:
$(render_config '<TUNNEL_UUID>')

No Cloudflare commands were executed.
OUTPUT
}

require_cloudflared_login() {
  [[ -f "${CRISP_MCP_ORIGINCERT}" ]] || die "Cloudflare origin certificate not found: ${CRISP_MCP_ORIGINCERT}. Run cloudflared tunnel login for the neatlyhealth.app zone, then copy ~/.cloudflared/cert.pem to ${CRISP_MCP_ORIGINCERT}"
}

origin_cert_json_field() {
  local field="$1"

  ORIGINCERT="${CRISP_MCP_ORIGINCERT}" FIELD="${field}" python - <<'PY'
import base64
import json
import os
import re
import sys

cert_path = os.environ["ORIGINCERT"]
field = os.environ["FIELD"]

try:
    cert_text = open(cert_path, encoding="utf-8").read()
except OSError as exc:
    print(f"failed to read origin cert: {exc}", file=sys.stderr)
    raise SystemExit(1)

match = re.search(
    r"-----BEGIN ARGO TUNNEL TOKEN-----\s*(.*?)\s*-----END ARGO TUNNEL TOKEN-----",
    cert_text,
    flags=re.S,
)
if not match:
    print("origin cert does not contain an Argo Tunnel token", file=sys.stderr)
    raise SystemExit(1)

token = "".join(match.group(1).split())
try:
    payload = json.loads(base64.b64decode(token))
except Exception as exc:
    print(f"failed to decode origin cert token: {exc}", file=sys.stderr)
    raise SystemExit(1)

value = payload.get(field)
if value is None:
    print(f"origin cert token is missing {field}", file=sys.stderr)
    raise SystemExit(1)

print(value)
PY
}

origin_cert_zone_name() {
  local cert_zone_id="$1"
  local cert_api_token

  cert_api_token="$(origin_cert_json_field apiToken)"
  CERT_ZONE_ID="${cert_zone_id}" CERT_API_TOKEN="${cert_api_token}" python - <<'PY'
import json
import os
import sys
import urllib.error
import urllib.request

zone_id = os.environ["CERT_ZONE_ID"]
api_token = os.environ["CERT_API_TOKEN"]
url = f"https://api.cloudflare.com/client/v4/zones/{zone_id}"
request = urllib.request.Request(
    url,
    headers={
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json",
    },
)

try:
    with urllib.request.urlopen(request, timeout=15) as response:
        payload = json.load(response)
except urllib.error.HTTPError as exc:
    print(f"Cloudflare zone lookup failed with HTTP {exc.code}", file=sys.stderr)
    raise SystemExit(1)
except Exception as exc:
    print(f"Cloudflare zone lookup failed: {exc}", file=sys.stderr)
    raise SystemExit(1)

zone_name = payload.get("result", {}).get("name")
if not zone_name:
    print("Cloudflare zone lookup did not return a zone name", file=sys.stderr)
    raise SystemExit(1)

print(zone_name)
PY
}

validate_origin_cert_zone() {
  local cert_zone_id
  local cert_zone_name

  cert_zone_id="$(origin_cert_json_field zoneID)" || die "failed to read Cloudflare origin certificate zone ID"

  if [[ -n "${CRISP_MCP_ZONE_ID}" ]]; then
    [[ "${cert_zone_id}" == "${CRISP_MCP_ZONE_ID}" ]] || die "origin certificate zone mismatch: ${CRISP_MCP_ORIGINCERT} has zone ID ${cert_zone_id}, expected ${CRISP_MCP_ZONE_ID}"
    return
  fi

  cert_zone_name="$(origin_cert_zone_name "${cert_zone_id}")" || die "failed to validate Cloudflare origin certificate zone"
  [[ "${cert_zone_name}" == "${CRISP_MCP_ZONE_NAME}" ]] || die "origin certificate zone mismatch: ${CRISP_MCP_ORIGINCERT} is for ${cert_zone_name}, expected ${CRISP_MCP_ZONE_NAME}"
}

find_tunnel_uuid() {
  local list_json

  if ! list_json="$(cloudflared tunnel --origincert "${CRISP_MCP_ORIGINCERT}" list --name "${CRISP_MCP_TUNNEL_NAME}" --output json)"; then
    return 1
  fi
  TUNNEL_LIST_JSON="${list_json}" python - "${CRISP_MCP_TUNNEL_NAME}" <<'PY'
import json
import os
import sys

name = sys.argv[1]
payload = os.environ.get("TUNNEL_LIST_JSON", "")
data = json.loads(payload or "[]")

if isinstance(data, list):
    tunnels = data
elif isinstance(data, dict):
    tunnels = data.get("tunnels") or data.get("result") or data.get("data") or []
else:
    tunnels = []

def is_deleted(value):
    return value not in (None, "", "0001-01-01T00:00:00Z", "0001-01-01T00:00:00+00:00")

for tunnel in tunnels:
    if not isinstance(tunnel, dict):
        continue
    tunnel_name = tunnel.get("name") or tunnel.get("Name")
    deleted_at = tunnel.get("deleted_at") or tunnel.get("deletedAt") or tunnel.get("DeletedAt")
    tunnel_uuid = tunnel.get("id") or tunnel.get("ID") or tunnel.get("uuid") or tunnel.get("UUID")
    if tunnel_name == name and not is_deleted(deleted_at) and tunnel_uuid:
        print(tunnel_uuid)
        break
PY
}

ensure_tunnel() {
  local tunnel_uuid

  if ! tunnel_uuid="$(find_tunnel_uuid)"; then
    die "failed to list Cloudflare Tunnels"
  fi
  if [[ -n "${tunnel_uuid}" ]]; then
    printf 'Using existing Cloudflare Tunnel %s (%s).\n' \
      "${CRISP_MCP_TUNNEL_NAME}" \
      "${tunnel_uuid}" >&2
  else
    printf 'Creating Cloudflare Tunnel %s.\n' "${CRISP_MCP_TUNNEL_NAME}" >&2
    cloudflared tunnel --origincert "${CRISP_MCP_ORIGINCERT}" create "${CRISP_MCP_TUNNEL_NAME}" >&2
    if ! tunnel_uuid="$(find_tunnel_uuid)"; then
      die "created tunnel, but failed to list Cloudflare Tunnels"
    fi
    [[ -n "${tunnel_uuid}" ]] || die "created tunnel, but could not resolve its UUID from cloudflared tunnel list"
  fi

  [[ -f "${HOME}/.cloudflared/${tunnel_uuid}.json" ]] || die "Cloudflare tunnel credentials file not found: ${HOME}/.cloudflared/${tunnel_uuid}.json"
  RESOLVED_TUNNEL_UUID="${tunnel_uuid}"
}

write_tunnel_config() {
  local tunnel_uuid="$1"
  local config_file

  config_file="$(config_file_path)"
  mkdir -p "$(dirname "${config_file}")"
  render_config "${tunnel_uuid}" >"${config_file}"
  printf 'Wrote Cloudflare Tunnel config: %s\n' "${config_file}"
}

route_dns() {
  local route_output

  printf 'Creating DNS route for %s.\n' "${CRISP_MCP_HOSTNAME}"
  if is_true "${CRISP_MCP_OVERWRITE_DNS}"; then
    if ! route_output="$(cloudflared tunnel --origincert "${CRISP_MCP_ORIGINCERT}" route dns --overwrite-dns \
      "${CRISP_MCP_TUNNEL_NAME}" \
      "${CRISP_MCP_HOSTNAME}" 2>&1)"; then
      printf '%s\n' "${route_output}" >&2
      return 1
    fi
  else
    if ! route_output="$(cloudflared tunnel --origincert "${CRISP_MCP_ORIGINCERT}" route dns \
      "${CRISP_MCP_TUNNEL_NAME}" \
      "${CRISP_MCP_HOSTNAME}" 2>&1)"; then
      printf '%s\n' "${route_output}" >&2
      return 1
    fi
  fi
  printf '%s\n' "${route_output}"
  validate_dns_route_output "${route_output}"
}

validate_dns_route_output() {
  local route_output="$1"

  ROUTE_OUTPUT="${route_output}" EXPECTED_HOSTNAME="${CRISP_MCP_HOSTNAME}" python - <<'PY'
import os
import re
import sys

output = os.environ["ROUTE_OUTPUT"]
expected = os.environ["EXPECTED_HOSTNAME"].rstrip(".")


def normalize(hostname: str) -> str:
    return hostname.strip().rstrip(".,;:")


def reject(actual: str) -> None:
    print(
        "error: unexpected DNS route hostname: "
        f"cloudflared routed {actual}, expected {expected}. "
        "Run cloudflared tunnel login with access to the correct Cloudflare zone.",
        file=sys.stderr,
    )
    raise SystemExit(1)


for pattern in (
    r"Added\s+CNAME\s+(\S+)",
    r"INF\s+(\S+)\s+is\s+already\s+configured\s+to\s+route",
):
    match = re.search(pattern, output)
    if match:
        actual = normalize(match.group(1))
        if actual != expected:
            reject(actual)

for candidate in re.findall(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)+", output):
    actual = normalize(candidate)
    if actual.startswith(expected + ".") and actual != expected:
        reject(actual)
PY
}

validate_tunnel_config() {
  cloudflared tunnel --origincert "${CRISP_MCP_ORIGINCERT}" --config "${CRISP_MCP_CONFIG}" ingress validate
  cloudflared tunnel --origincert "${CRISP_MCP_ORIGINCERT}" --config "${CRISP_MCP_CONFIG}" ingress rule "https://${CRISP_MCP_HOSTNAME}${CRISP_MCP_PATH}"
}

setup_tunnel() {
  preflight_commands
  validate_origin_service
  require_cloudflared_login
  validate_origin_cert_zone

  ensure_tunnel
  route_dns
  write_tunnel_config "${RESOLVED_TUNNEL_UUID}"
  validate_tunnel_config

  cat <<OUTPUT

Cloudflare Tunnel setup complete.
Tunnel name: ${CRISP_MCP_TUNNEL_NAME}
Tunnel UUID: ${RESOLVED_TUNNEL_UUID}
Public hostname: ${CRISP_MCP_HOSTNAME}
Origin service: ${ORIGIN_SERVICE}
Config path: ${CRISP_MCP_CONFIG}
Origin cert: ${CRISP_MCP_ORIGINCERT}
Remote MCP URL: https://${CRISP_MCP_HOSTNAME}${CRISP_MCP_PATH}
OUTPUT
}

require_tunnel_config() {
  local config_file

  config_file="$(config_file_path)"
  [[ -f "${config_file}" ]] || die "Cloudflare Tunnel config not found: ${CRISP_MCP_CONFIG}. Run scripts/crisp-mcp-tunnel.sh setup first."
}

run_fastmcp_server_foreground() {
  require_command uv
  validate_standalone_server_policy

  exec uv run python -m crisp_mcp \
    --transport "${CRISP_MCP_TRANSPORT}" \
    --host "${CRISP_MCP_BIND}" \
    --port "${CRISP_MCP_PORT}" \
    --path "${CRISP_MCP_PATH}"
}

start_fastmcp_server_background() {
  validate_tunnel_server_policy
  printf 'Starting FastMCP server on %s.\n' "$(server_url)" >&2
  uv run python -m crisp_mcp \
    --transport "${CRISP_MCP_TRANSPORT}" \
    --host "${CRISP_MCP_BIND}" \
    --port "${CRISP_MCP_PORT}" \
    --path "${CRISP_MCP_PATH}" &
  SERVER_PID="$!"
}

wait_for_origin_service() {
  printf 'Waiting for origin service: %s\n' "${ORIGIN_SERVICE}" >&2
  ORIGIN_WAIT_URL="${ORIGIN_SERVICE}" python - <<'PY'
import os
import sys
import time
import urllib.error
import urllib.request

url = os.environ["ORIGIN_WAIT_URL"]
deadline = time.monotonic() + 30
last_error = "origin did not respond"

while True:
    try:
        request = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(request, timeout=1):
            pass
        raise SystemExit(0)
    except urllib.error.HTTPError:
        raise SystemExit(0)
    except Exception as exc:
        last_error = str(exc)

    if time.monotonic() >= deadline:
        print(f"error: timed out waiting for origin service {url}: {last_error}", file=sys.stderr)
        raise SystemExit(1)

    time.sleep(0.25)
PY
}

warn_origin_override_with_default_server() {
  if [[ "${ORIGIN_SERVICE}" == "${DEFAULT_ORIGIN_SERVICE}" ]] || is_true "${SKIP_SERVER}"; then
    return
  fi

  printf 'warning: origin service is %s; the script will still start FastMCP on %s, but cloudflared will route to %s.\n' \
    "${ORIGIN_SERVICE}" \
    "$(server_url)" \
    "${ORIGIN_SERVICE}" >&2
}

run_cloudflared_tunnel_foreground() {
  require_command cloudflared
  require_tunnel_config

  exec cloudflared tunnel --origincert "${CRISP_MCP_ORIGINCERT}" --config "${CRISP_MCP_CONFIG}" run "${CRISP_MCP_TUNNEL_NAME}"
}

cleanup_children() {
  if [[ -n "${TUNNEL_PID}" ]] && kill -0 "${TUNNEL_PID}" 2>/dev/null; then
    kill "${TUNNEL_PID}" 2>/dev/null || true
    wait "${TUNNEL_PID}" 2>/dev/null || true
  fi

  if [[ -n "${SERVER_PID}" ]] && kill -0 "${SERVER_PID}" 2>/dev/null; then
    kill "${SERVER_PID}" 2>/dev/null || true
    wait "${SERVER_PID}" 2>/dev/null || true
  fi
}

handle_signal() {
  trap - EXIT INT TERM
  cleanup_children
  exit 130
}

run_tunnel_with_server_orchestration() {
  local tunnel_status

  preflight_commands
  validate_origin_service
  validate_tunnel_server_policy
  require_tunnel_config
  warn_origin_override_with_default_server

  trap cleanup_children EXIT
  trap handle_signal INT TERM

  if is_true "${SKIP_SERVER}"; then
    printf 'Skipping FastMCP server startup; expecting origin service at %s.\n' "${ORIGIN_SERVICE}" >&2
  else
    start_fastmcp_server_background
  fi

  wait_for_origin_service

  printf 'Starting Cloudflare Tunnel for https://%s%s.\n' "${CRISP_MCP_HOSTNAME}" "${CRISP_MCP_PATH}" >&2
  cloudflared tunnel --origincert "${CRISP_MCP_ORIGINCERT}" --config "${CRISP_MCP_CONFIG}" run "${CRISP_MCP_TUNNEL_NAME}" &
  TUNNEL_PID="$!"

  set +e
  wait "${TUNNEL_PID}"
  tunnel_status="$?"
  set -e

  return "${tunnel_status}"
}

not_implemented() {
  die "the '$1' command is planned for a later implementation phase"
}

main() {
  local command="${1:-help}"
  if (($# > 0)); then
    shift
  fi

  case "${command}" in
  help | -h | --help)
    usage
    ;;
  dry-run)
    parse_options "$@"
    dry_run
    ;;
  setup)
    parse_options "$@"
    setup_tunnel
    ;;
  run)
    parse_options "$@"
    run_tunnel_with_server_orchestration
    ;;
  server)
    parse_options "$@"
    run_fastmcp_server_foreground
    ;;
  tunnel)
    parse_options "$@"
    run_cloudflared_tunnel_foreground
    ;;
  status)
    parse_options "$@"
    not_implemented "${command}"
    ;;
  *)
    die "unknown command: ${command}"
    ;;
  esac
}

main "$@"
