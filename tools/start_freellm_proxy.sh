#!/usr/bin/env bash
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