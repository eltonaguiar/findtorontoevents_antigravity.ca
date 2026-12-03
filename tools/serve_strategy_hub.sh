#!/usr/bin/env bash
# Serve the paper-trading strategy hub locally (no Pages deploy needed).
# Uses serve_strategy_hub.py so /code/<repo-path> links work (plain http.server does not).
#   ./tools/serve_strategy_hub.sh [port]
PORT="${1:-8099}"
cd "$(dirname "$0")/.." || exit 1
echo "Strategy Hub -> http://localhost:$PORT/   (Ctrl-C to stop; /code/ enabled)"
exec python3 tools/serve_strategy_hub.py "$PORT"
