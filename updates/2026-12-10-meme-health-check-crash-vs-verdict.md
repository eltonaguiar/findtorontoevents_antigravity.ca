# `Meme Coin Scanner v2`: the health monitor's verdict and a crash were the same green

## The step

```yaml
- name: Health Check
  continue-on-error: true
  run: |
    echo "=== Running Health Check ==="
    pip install requests -q
    python scripts/meme_scanner_monitor.py || true
```

`scripts/meme_scanner_monitor.py` exits **1 when it finds issues** (`overall_status == 'issues_detected'`) and **0 when
healthy** - a verdict, not a crash. A traceback also exits 1. With `|| true` plus `continue-on-error`, all three outcomes
were green.

The scanner it monitors has not produced fresh data since **2026-12-09T21:39** (`data_freshness` CRITICAL, 153 signals,
4.6% win rate) - so the monitor has had something to say for hours and the workflow reported success.

## Fix

The monitor prints `OVERALL STATUS:` immediately before exiting, so that line separates a verdict from a crash:

```bash
rc=0
python scripts/meme_scanner_monitor.py > /tmp/monitor.log 2>&1 || rc=$?
cat /tmp/monitor.log
if ! grep -q "OVERALL STATUS" /tmp/monitor.log; then
  echo "::error title=meme scanner monitor crashed::no OVERALL STATUS line ..."
  exit 1
fi
if [ "$rc" != "0" ]; then
  echo "::warning title=meme scanner unhealthy::monitor reported ISSUES DETECTED ..."
fi
```

- **crash** -> no marker -> `::error` + exit 1
- **unhealthy verdict** -> `::warning`, run stays green (the scanner being broken is the incident; a red hourly build would
  just be noise on top of it, and the warning is visible on every run page)
- **healthy** -> nothing

`continue-on-error` removed; `|| rc=$?` used rather than `; rc=$?` because Actions runs `bash -e` - the lesson from
wakeup #305, where a bare status capture aborted before the assignment.

## Verified under `bash -e` with a stub monitor

| stub | step exit | output |
|---|---|---|
| prints `OVERALL STATUS: HEALTHY`, exit 0 | 0 | — |
| prints `OVERALL STATUS: ISSUES DETECTED`, exit 1 | **0** | `::warning title=meme scanner unhealthy::...` |
| raises, no marker | **1** | `::error title=meme scanner monitor crashed::...` |

## Corpus effect

| | before | after |
|---|---|---|
| Q7 findings | 2 | **1** |
| blocking violations | 9 | **8** |
| aggregate score | 98.0 | **98.0** |
