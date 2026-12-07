#!/usr/bin/env bash
# Foreground launcher for the litellm-4000 systemd unit.
# Installed at ~/build/litellm_service_run.sh.
#
# Used as the unit's ExecStart instead of tools/start_litellm_proxy.sh, because
# that script's port guard is currently broken in the main checkout's working
# tree (`ss -ltn | grep -q ": "` matches every listening socket, so it always
# exits claiming "already listening"). systemd supplies LITELLM_MASTER_KEY via
# the 10-master-key.conf drop-in, and CONFIG via 20-box-local-aliases.conf.
set -euo pipefail

cd "${REPO_DIR:-/home/eaguiar2015/findtorontoevents_antigravity.ca}"
CONFIG="${CONFIG:-litellm_config.yaml}"
PORT="${PORT:-4000}"

if [[ ! -f "$CONFIG" ]]; then
  echo "[litellm-4000] config not found: $CONFIG" >&2
  exit 1
fi
if [[ -z "${LITELLM_MASTER_KEY:-}" ]]; then
  echo "[litellm-4000] LITELLM_MASTER_KEY is not set; refusing to start an open proxy" >&2
  exit 1
fi

echo "[litellm-4000] starting $(date -u +%FT%TZ) config=$CONFIG port=$PORT"
exec .venv/bin/litellm --config "$CONFIG" --port "$PORT"
