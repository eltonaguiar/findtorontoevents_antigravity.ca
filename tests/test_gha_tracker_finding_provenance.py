"""A finding must be program-emitted harm, not log plumbing.

Measured on the 2026-12-08 snapshot: 862 findings over logs with zero
`##[error]` lines and 14/14 green runs. The inflation came from three families
that are not defects at all - the runner's printed `run:` block, deliberate
asset-class corrections, and caught fallbacks - plus one structural problem:
`findings` mixed "the run failed" with "the run lost a capability".

Each case below is a real line from the eight archived run zips the tracker was
re-run over (scratch/t49_logs/*.zip), so the fixtures cannot drift from the logs.
"""
import importlib.util
import os
import re
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "tools" / "gha_job_tracker.py"
ZIP_DIR = Path(os.environ.get(
    "GHA_TRACKER_ZIPS",
    r"C:\Users\zerou\AppData\Local\hermes\cache\scratch\t49_logs"))

TS = "2026-12-08T18:30:04.1668869Z "
PYTS = "2026-12-08 19:31:39,688 "


@pytest.fixture(scope="module")
def tracker():
    spec = importlib.util.spec_from_file_location("gha_job_tracker", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def findings(tracker, text, step_failed=False):
    return tracker.classify_log(text, step_failed=step_failed)["findings"]


def suppressed(tracker, text, step_failed=False):
    return tracker.classify_log(text, step_failed=step_failed)["suppressed"]


def cats(tracker, text, step_failed=False):
    return {cat for cat, _tier in findings(tracker, text, step_failed)}


# --- echoed `run:` block: never a finding -------------------------------

ECHO_TIMEOUT = (
    TS + '\x1b[36;1m      echo "Rebase failed or timed out (likely JSON conflict), '
         'falling back to merge..."\x1b[0m\n'
    + TS + "Rebase failed or timed out (likely JSON conflict), falling back to merge...\n"
    + TS + "FATAL: deepen fetch timed out after 90s - shallow repo cannot rebase\n"
    + TS + "Rebase failed or timed out, aborting rebase and trying merge strategy..."
)


def test_echoed_timeout_script_is_not_a_finding(tracker):
    assert "timeout" not in cats(tracker, ECHO_TIMEOUT)
    reasons = {(cat, reason) for cat, reason in suppressed(tracker, ECHO_TIMEOUT)}
    assert ("timeout", "echoed_script") in reasons


def test_echoed_payload_counts_once_the_step_failed(tracker):
    """Same words, non-zero step exit: the fallback itself broke."""
    assert "timeout" in cats(tracker, ECHO_TIMEOUT, step_failed=True)


def test_ansi_highlighted_comment_is_not_a_finding(tracker):
    line = TS + "\x1b[36;1m  # ModuleNotFoundError when run by path (its own sys.path.insert is at\x1b[0m"
    assert cats(tracker, line) == set()


def test_plain_echo_command_is_not_a_finding(tracker):
    line = TS + '      echo "Rebase failed or timed out (likely JSON conflict)"'
    assert cats(tracker, line) == set()


# --- deliberate asset-class corrections --------------------------------

MISTAG = (TS + "[WARNING] STOCKS#7 mistag override: pick 705 symbol=RIOT "
               "upstream category=crypto but classifier=equity - overriding to equity")


def test_intentional_override_is_suppressed_not_counted(tracker):
    assert "asset_class_mismatch" not in cats(tracker, MISTAG)
    assert ("asset_class_mismatch", "intentional_override") in suppressed(tracker, MISTAG)


def test_override_churn_past_the_floor_is_one_finding(tracker):
    lines = [MISTAG.replace("pick 705", f"pick {i}") for i in range(60)]
    got = findings(tracker, "\n".join(lines))
    assert list(got) == [("asset_class_override_churn", "degraded")]
    assert len(got[("asset_class_override_churn", "degraded")]) == 1


# --- handled fallbacks --------------------------------------------------

def test_handled_missing_live_state_file_is_suppressed(tracker):
    line = (TS + "  [WARN] Could not load /w/mercury2/data/active_picks.json: "
                "[Errno 2] No such file or directory: '/w/mercury2/data/active_picks.json'")
    assert "missing_file" not in cats(tracker, line)
    assert ("missing_file", "handled_fallback") in suppressed(tracker, line)


def test_non_fatal_caught_failure_is_suppressed(tracker):
    line = (TS + "  [INVERSE_LOSER] Failed (non-fatal): [Errno 2] No such file or "
                "directory: '/w/audit_trail/data/dashboard_payload.json'")
    assert "missing_file" not in cats(tracker, line)


# --- genuine defects that must still be reported ------------------------

GENUINE = [
    (TS + "RF training failed: No module named 'sklearn'", "module_not_found", "degraded"),
    (TS + "  [v11.6] transaction_costs not available (using defaults): "
          "No module named 'transaction_costs'", "module_not_found", "degraded"),
    (TS + "FileNotFoundError: [Errno 2] No such file or directory: 'data/active_picks.json'",
     "missing_file", "failure"),
    (PYTS + "- yfinance - ERROR - HTTP Error 404: {\"quoteSummary\":{\"result\":null,"
            "\"error\":{\"code\":\"Not Found\",\"description\":\"Quote not found for "
            "symbol: ZW=F-USD\"}}}", "http_404", "failure"),
    (TS + " WARNING GET https://data-api.binance.vision/fapi/v1/premiumIndex "
          "returned 404 (no retry)", "http_404", "degraded"),
    (TS + "##[error]Process completed with exit code 1.", "gha_error_annotation", "failure"),
]


@pytest.mark.parametrize("line,category,tier", GENUINE)
def test_genuine_defect_survives(tracker, line, category, tier):
    got = findings(tracker, line)
    assert (category, tier) in got, got


def test_traceback_is_a_failure_not_a_degradation(tracker):
    text = "\n".join([
        TS + "Traceback (most recent call last):",
        TS + '  File "x.py", line 1, in <module>',
        TS + "ValueError: boom",
    ])
    assert ("python_traceback", "failure") in findings(tracker, text)


def test_step_failure_promotes_degraded_to_failure(tracker):
    line = TS + "RF training failed: No module named 'sklearn'"
    assert ("module_not_found", "degraded") in findings(tracker, line)
    assert ("module_not_found", "failure") in findings(tracker, line, step_failed=True)


# --- the eight archived run zips ----------------------------------------

def _job_texts(zip_path):
    """One text per job, the same way `extract_logs` splits a run log zip."""
    zf = zipfile.ZipFile(zip_path)
    by_job, roots = {}, {}
    for name in zf.namelist():
        if "/" in name:
            job, rest = name.split("/", 1)
            if rest != "system.txt":
                by_job.setdefault(job, []).append(name)
        else:
            m = re.match(r"^\d+_(.+)\.txt$", name)
            if m:
                roots[m.group(1)] = name
    out = {}
    for job in set(by_job) | set(roots):
        members = by_job.get(job)
        if members:
            out[job] = "".join(zf.read(m).decode("utf-8", "replace") for m in sorted(members))
        else:
            out[job] = zf.read(roots[job]).decode("utf-8", "replace")
    return out


@pytest.mark.skipif(not ZIP_DIR.is_dir(), reason="archived run zips not present")
def test_archived_zips_have_no_echo_override_or_fallback_findings(tracker):
    """Acceptance: the same 8 run zips, 0 findings for the false-positive classes."""
    zips = sorted(ZIP_DIR.glob("*.zip"))
    assert len(zips) == 8, [z.name for z in zips]
    bad, samples = [], []
    for path in zips:
        for job, text in _job_texts(path).items():
            mined = tracker.classify_log(text)
            for (cat, tier), lines in mined["findings"].items():
                samples += lines
                if cat in ("timeout", "asset_class_mismatch", "asset_class_override_churn"):
                    bad.append((path.name, job, cat, lines[0][:120]))
                if cat == "missing_file" and any(
                        "Could not load" in s or "non-fatal" in s for s in lines):
                    bad.append((path.name, job, cat, lines[0][:120]))
    assert bad == [], bad

    joined = "\n".join(samples)
    for expected in ("sklearn", "transaction_costs", "data/active_picks.json",
                     "ZW=F-USD", "fapi/v1/premiumIndex"):
        assert expected in joined, expected
