#!/usr/bin/env bash
# ftp_upload_with_report.sh — upload ONE file over FTP and RECORD the outcome.
#
# WHY THIS EXISTS
# ---------------
# The live-monitor deploy uploaded files with
#   curl -T "$file" "ftp://..." --silent || echo "  WARNING: failed to upload $filename"
# so a rejected or stalled transfer still exited 0. A run with 36 failed uploads
# (each dying at --max-time 30) reported SUCCESS while nothing reached the host.
#
# CONTRACT
#   * called once per file, so one bad file never aborts the rest of the batch
#   * the curl exit code, the filename and curl's own error text are stored in
#     $FTP_UPLOAD_STATE_DIR/upload_failures.log and echoed as ::error::
#   * ALWAYS exits 0. The step's exit status is decided by
#     assert_ftp_uploads.sh, run once after every file has been attempted.
#
# USAGE (inside a workflow step)
#   FTP_UPLOAD_STATE_DIR="$RUNNER_TEMP/ftp-upload-godaddy"
#   bash .github/scripts/ftp_upload_with_report.sh \
#     <local-file> <ftp-url> [extra curl args...]
#
# Requires FTP_USER / FTP_PASS in the environment. CURL_BIN overrides the curl
# binary (used by tests/test_silent_green_workflows.py).
set -uo pipefail

LOCAL="${1:-}"
REMOTE="${2:-}"
if [ -z "$LOCAL" ] || [ -z "$REMOTE" ]; then
  echo "::error::usage: $0 <local-file> <remote-url> [curl args...]" >&2
  exit 2
fi
shift 2

if [ -z "${FTP_USER:-}" ]; then
  echo "::error::ftp_upload_with_report: FTP_USER is not set" >&2
  exit 2
fi
if [ -z "${FTP_PASS:-}" ]; then
  echo "::error::ftp_upload_with_report: FTP_PASS is not set" >&2
  exit 2
fi

CURL_BIN="${CURL_BIN:-curl}"
STATE_DIR="${FTP_UPLOAD_STATE_DIR:-${RUNNER_TEMP:-/tmp}/ftp-upload-state}"
mkdir -p "$STATE_DIR"
FAIL_LOG="$STATE_DIR/upload_failures.log"
ATTEMPT_LOG="$STATE_DIR/upload_attempts.log"
touch "$FAIL_LOG" "$ATTEMPT_LOG"

NAME="$(basename "$LOCAL")"
ERR_FILE="$(mktemp)"
trap 'rm -f "$ERR_FILE"' EXIT

# --silent keeps the log readable; --show-error is what re-enables curl's own
# diagnostic text, which is the thing the old `|| echo` threw away.
echo "  Uploading $NAME ..."
if "$CURL_BIN" -T "$LOCAL" "$REMOTE" \
     --user "$FTP_USER:$FTP_PASS" \
     --ftp-create-dirs --insecure --silent --show-error --fail \
     "$@" 2>"$ERR_FILE"; then
  echo "  OK   $NAME"
  printf 'OK\t%s\n' "$REMOTE" >>"$ATTEMPT_LOG"
  exit 0
else
  status=$?
fi

message="$(tr '\r\n' '  ' <"$ERR_FILE" | tr -s ' ' | sed -e 's/^ //' -e 's/ *$//')"
[ -n "$message" ] || message="<curl produced no error text>"

# Loud, immediate, and attributable to one file. The batch keeps going.
echo "::error::FTP upload FAILED: $NAME -> $REMOTE (curl exit $status) -- $message"
printf 'FAIL\t%s\trc=%s\t%s\n' "$NAME" "$status" "$message" >>"$FAIL_LOG"
printf 'FAIL\t%s\n' "$REMOTE" >>"$ATTEMPT_LOG"
exit 0
