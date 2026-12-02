#!/usr/bin/env bash
# assert_ftp_uploads.sh — turn recorded FTP upload failures into a RED step.
#
# Run this ONCE at the end of a deploy step, after ftp_upload_with_report.sh has
# been called for every file. Exits 1 if any upload failed, and also if no upload
# was attempted at all (an empty glob looked exactly like a successful deploy).
#
# USAGE
#   FTP_UPLOAD_STATE_DIR="$RUNNER_TEMP/ftp-upload-godaddy" \
#     bash .github/scripts/assert_ftp_uploads.sh "torontoevent.net live-monitor/api"
#
# Optional: $GITHUB_STEP_SUMMARY receives a per-file failure table.
set -uo pipefail

LABEL="${1:-FTP deploy}"
STATE_DIR="${FTP_UPLOAD_STATE_DIR:-${RUNNER_TEMP:-/tmp}/ftp-upload-state}"
FAIL_LOG="$STATE_DIR/upload_failures.log"
ATTEMPT_LOG="$STATE_DIR/upload_attempts.log"

attempts=0
if [ -s "$ATTEMPT_LOG" ]; then
  attempts=$(grep -c '' "$ATTEMPT_LOG")
fi

failures=0
if [ -s "$FAIL_LOG" ]; then
  failures=$(grep -c '' "$FAIL_LOG")
fi

if [ "$attempts" -eq 0 ]; then
  echo "::error::${LABEL}: no FTP upload was attempted (empty file glob / skipped loop?) — refusing to report success"
  exit 1
fi

if [ "$failures" -eq 0 ]; then
  echo "${LABEL}: ${attempts} file(s) uploaded OK"
  exit 0
fi

echo "::error::${LABEL}: ${failures} of ${attempts} upload(s) FAILED — see per-file annotations above"
while IFS=$'\t' read -r _ name rc msg; do
  echo "  FAILED ${name} (curl exit ${rc#rc=}): ${msg}"
done <"$FAIL_LOG"

if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  {
    echo ""
    echo "### ❌ ${LABEL}: ${failures} of ${attempts} upload(s) failed"
    echo ""
    echo "| file | curl exit | curl error |"
    echo "| --- | --- | --- |"
    while IFS=$'\t' read -r _ name rc msg; do
      echo "| \`${name}\` | \`${rc#rc=}\` | ${msg//|/\\|} |"
    done <"$FAIL_LOG"
  } >>"$GITHUB_STEP_SUMMARY"
fi

exit 1
