#!/usr/bin/env bash
# Hourly Theory Lab paper_tracker mark+resolve → hub sync (PAPER ONLY).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
LOG_DIR="$ROOT/logs/theory_lab_paper_mark"
mkdir -p "$LOG_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="$LOG_DIR/mark_${STAMP}.log"
{
  echo "=== theory_lab_paper_mark $STAMP ==="
  python3 tools/theory_lab_paper_mark.py
  python3 tools/theory_lab_close_readiness.py || true
} 2>&1 | tee "$LOG"
# keep last 48 logs
ls -1t "$LOG_DIR"/mark_*.log 2>/dev/null | tail -n +49 | xargs -r rm -f
ln -sfn "$LOG" "$LOG_DIR/latest.log"
