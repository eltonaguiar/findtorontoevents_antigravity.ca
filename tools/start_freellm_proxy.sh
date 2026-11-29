#!/usr/bin/env bash
# TARGET PORT: 4001  (FreeLLM gateway — 38 models, providers kilo/opencode/gemini/pins/openrouter)
#   Config: ~/freellm/litellm_config.runtime.yaml   Venv: ~/freellm/.venv
#   Service: freellm-proxy.service (systemd user unit, enabled)   Log: journald
# Do NOT confuse with tools/start_litellm_proxy.sh (port 4000, repo proxy).
#
# start_freellm_proxy.sh — start the FreeLLM proxy on :4001.
# Delegates to ~/freellm/tools/start_litellm_proxy.sh.
# Keeps ALLOW_PAID_SPILLOVER=0 to match freellm-proxy.service.
set -euo pipefail

FREELLM_DIR="${FREELLM_DIR:-$HOME/freellm}"
SCRIPT="$FREELLM_DIR/tools/start_litellm_proxy.sh"

if [[ ! -f "$SCRIPT" ]]; then
  echo "ERROR: freellm start script not found: $SCRIPT" >&2
  exit 1
fi

export ALLOW_PAID_SPILLOVER="${ALLOW_PAID_SPILLOVER:-0}"
cd "$FREELLM_DIR"
exec bash "$SCRIPT" --port 4001 "$@"