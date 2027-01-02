"""The Rapid Validation workflow retries ONLY the GoDaddy challenge page, within a budget.

Pins the 2026-12-27 fix. Both torontoevent.net calls used to fail the run on the
first HTML answer, even though the host serves its "One moment, please..." page
for minutes at a time and then real JSON: run 52141566904 got HTTP 200 and 7317
bytes of HTML, and the same status URL answered real JSON minutes later. A retry
that also swallowed real errors would hide exactly the failures this workflow
exists to notice, so the challenge is matched by its body prefix and every other
outcome leaves the loop.
"""
import re
import subprocess
import tempfile
from pathlib import Path

import yaml

WF = (Path(__file__).resolve().parent.parent
      / ".github" / "workflows" / "torontoevent-rapid-validation.yml")
TRIGGER = "Trigger validation on torontoevent.net server"
STATUS = "Check deployed status on torontoevent.net"


def _steps():
    doc = yaml.safe_load(WF.read_text(encoding="utf-8"))
    return {s.get("name"): s.get("run", "") for s in doc["jobs"]["rapid-validation"]["steps"]}


def test_both_steps_retry_only_on_the_html_challenge():
    steps = _steps()
    for name in (TRIGGER, STATUS):
        run = steps[name]
        assert "CHALLENGE_BUDGET" in run and "deadline" in run, name
        # the retry branch is keyed on the HTML prefixes and nothing else
        assert re.search(r"\*'<html'\*\|\*'<!doctype'\*", run), name


def test_the_budget_is_bounded_and_its_exhaustion_is_an_error():
    steps = _steps()
    for name in (TRIGGER, STATUS):
        run = steps[name]
        assert "CHALLENGE_BUDGET:-600" in run, name
        assert "::error title=rapid-validation::" in run, name
        assert "exit 1" in run.split("deadline", 1)[1], name


def test_the_real_json_error_path_is_untouched():
    run = _steps()[TRIGGER]
    # the pre-existing parser still decides success: unparseable body or ok=false -> exit 1
    assert "Response (unparseable)" in run
    assert "if not ok:" in run and "sys.exit(1)" in run


def _run_loop(run, stub):
    """Execute the retry loop from `run` in bash with `stub` replacing curl/date/sleep."""
    lines = run.splitlines()
    start = next(i for i, ln in enumerate(lines) if "CHALLENGE_BUDGET=" in ln)
    esac = next(i for i, ln in enumerate(lines[start:], start) if ln.strip().startswith("esac"))
    end = next(i for i, ln in enumerate(lines[esac:], esac) if ln.strip() == "done")
    script = "set -u\n" + stub + "\n" + "\n".join(lines[start:end + 1]) + '\necho "LOOP-EXITED"\n'
    with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False, dir="/tmp") as fh:
        fh.write(script)
        path = fh.name
    return subprocess.run(["bash", path], capture_output=True, text=True, timeout=30)


def test_challenge_then_json_retries_then_continues():
    stub = r'''
sleep() { :; }
VALIDATION_KEY=k
COUNTER=$(mktemp)
curl() {
  out=/dev/stdout
  while [ $# -gt 0 ]; do [ "$1" = "-o" ] && out=$2; shift; done
  n=$(( $(cat "$COUNTER" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$COUNTER"
  if [ "$n" -le 2 ]; then printf '<!DOCTYPE html><html><title>One moment, please...</title>' > "$out"
  else printf '{"ok": true}' > "$out"; fi
  echo 200
}
'''
    res = _run_loop(_steps()[TRIGGER], stub)
    assert "LOOP-EXITED" in res.stdout, res.stderr
    assert "attempt 3" in res.stdout, res.stdout
    assert res.returncode == 0


def test_a_non_challenge_body_is_not_retried():
    stub = r'''
sleep() { :; }
VALIDATION_KEY=k
curl() {
  out=/dev/stdout
  while [ $# -gt 0 ]; do [ "$1" = "-o" ] && out=$2; shift; done
  printf '{"ok": false, "error": "db down"}' > "$out"
  echo 200
}
'''
    res = _run_loop(_steps()[TRIGGER], stub)
    assert "LOOP-EXITED" in res.stdout, res.stderr
    assert "attempt 1" in res.stdout and "attempt 2" not in res.stdout


def test_an_exhausted_budget_fails_instead_of_looping():
    stub = r'''
sleep() { :; }
VALIDATION_KEY=k
CLOCK=$(mktemp); echo 1000000 > "$CLOCK"
date() { v=$(( $(cat "$CLOCK") + 100000 )); echo "$v" > "$CLOCK"; echo "$v"; }
curl() {
  out=/dev/stdout
  while [ $# -gt 0 ]; do [ "$1" = "-o" ] && out=$2; shift; done
  printf '<html><title>One moment, please...</title>' > "$out"
}
'''
    res = _run_loop(_steps()[TRIGGER], stub)
    assert res.returncode == 1
    assert "host-side block" in res.stdout, res.stdout
