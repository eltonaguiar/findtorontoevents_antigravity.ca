"""The log miner must catch the real defect and ignore the log plumbing.

Every case here was a measured false positive or a measured true positive from
the 2026-12-07 pass over 842 job logs. The distinction matters more than raw
recall: a miner that reports `| 429 ++` diffstat rows as rate limits gets
ignored, and then the real `HTTP 429` is ignored with it.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.gha_job_tracker import mine_log, useful_line

TS = "2026-12-07T18:33:36.4342799Z "


def cats(line: str) -> list[str]:
    return sorted(mine_log(line))


# --- true positives (measured on 2026-12-07) -------------------------------


def test_stock_ticker_against_crypto_api_is_flagged():
    # alpha-engine-fast/live, dynamic-alpha-engine: AMD is an equity, the
    # provider is CryptoCompare, and it fails 401 - green run, no data.
    line = TS + "  [RIDER KLINES] CryptoCompare failed for AMD: HTTP Error 401: Unauthorized"
    assert "http_401_403" in cats(line)


def test_dead_symbol_is_flagged():
    assert cats(TS + "  MATICUSDT/1h: Exchange or symbol not found.") == [
        "symbol_lookup_failed"]


def test_intentional_mistag_override_is_not_a_finding():
    # The guard correcting a pick is not a defect: 2026-12-08 counted 36 of
    # these as `asset_class_mismatch` across green runs.
    line = TS + ("[WARNING] STOCKS#7 mistag override: pick 705 symbol=RIOT "
                 "upstream category=crypto but classifier=equity")
    assert "asset_class_mismatch" not in cats(line)


def test_unresolved_upstream_mistag_is_flagged():
    # No override/correction on the line: the mismatch stands.
    line = TS + "Mismatch: upstream category=crypto but classifier=equity for BTC"
    assert "asset_class_mismatch" in cats(line)


def test_missing_macro_module_is_flagged():
    assert cats(TS + "fredapi failed for DTWEXBGS: No module named 'fredapi'") == [
        "module_not_found"]


def test_handled_missing_file_is_not_a_finding():
    # `_load_json` catches FileNotFoundError for gitignored live-state files and
    # returns []; a WARN plus "could not load" is the handler working.
    line = TS + "  [WARN] Could not load active_picks.json: [Errno 2] No such file or directory: '/x'"
    assert "missing_file" not in cats(line)


def test_missing_input_file_in_a_traceback_is_flagged():
    line = TS + "FileNotFoundError: [Errno 2] No such file or directory: 'data/active_picks.json'"
    assert "missing_file" in cats(line)


def test_futures_endpoint_404_is_flagged():
    line = TS + " WARNING GET https://data-api.binance.vision/fapi/v1/premiumIndex returned 404 (no retry)"
    assert "http_404" in cats(line)


# --- false positives that must stay quiet ---------------------------------


def test_diffstat_line_count_is_not_a_rate_limit():
    # `| 429 ++` is 429 changed lines, not HTTP 429.
    assert mine_log("  .../hindsight/evaluations/x.json    |  429 ++") == {}


def test_diffstat_line_count_is_not_a_404():
    assert mine_log("  file.json | 404 +--") == {}


def test_branch_name_containing_404_is_ignored():
    line = TS + " * [new branch]  docs/hub-code-links-404-2026-12-03 -> origin/x"
    assert "http_404" not in cats(line)


def test_page_title_with_crypto_and_stocks_is_not_a_mismatch():
    # A category header is not an asset-class conflict.
    assert mine_log('"workflow_name": "Daily Picks Snapshot  Crypto, Forex & Stocks",') == {}
    assert mine_log(TS + "  Stocks: 0 | Crypto: 0 | Forex: 0") == {}


def test_echoed_comment_is_ignored():
    line = TS + "# tools/db_env and die with ModuleNotFoundError without it."
    assert useful_line(line) is False
    assert mine_log(line) == {}


def test_pytest_skip_reason_is_ignored():
    line = TS + "SKIPPED [1] tests/test_x.py:13: could not import 'pydantic': No module named 'pydantic'"
    assert mine_log(line) == {}


def test_indented_comment_after_timestamp_is_ignored():
    # Some streams indent before the timestamp; stripping must still find the `#`.
    assert useful_line("  2026-12-07T18:33:39.9946460Z # the /audit URL 404'd.") is False


# --- structural contract ---------------------------------------------------


def test_samples_are_capped():
    text = "\n".join(["No module named 'x'"] * 20)
    hits = mine_log(text)
    assert len(hits["module_not_found"]) <= 3

# --- attempts: the default jobs view erases fail-then-pass ------------------


def test_attempt_verdicts_counts_failures_per_attempt():
    from tools.gha_job_tracker import attempt_verdicts

    jobs = [
        {"run_attempt": 1, "conclusion": "failure"},
        {"run_attempt": 1, "conclusion": "failure"},
        {"run_attempt": 2, "conclusion": "success"},
    ]
    assert attempt_verdicts(jobs) == {1: 2, 2: 0}


def test_fail_then_pass_is_detected():
    from tools.gha_job_tracker import fail_then_pass

    # Red on attempt 1, green on attempt 2 -> a flake, reported as such.
    assert fail_then_pass({1: 2, 2: 0}, "success") is True
    # Green throughout: nothing to report.
    assert fail_then_pass({1: 0, 2: 0}, "success") is False
    # Still red: an ordinary failure, not a flake.
    assert fail_then_pass({1: 0, 2: 1}, "failure") is False
    # Single attempt that failed: not fail-then-pass.
    assert fail_then_pass({1: 1}, "success") is False


def test_ansi_coloured_comment_is_not_a_finding():
    """GitHub colourises echoed shell, so the `#` sat behind an ANSI escape.

    Every colourised comment line became a finding:
      mysql-trading-sync     `# ModuleNotFoundError when run by path ...`
      deploy-riseoftheclaw   `# On API error (e.g. 403 rate limit / 5xx) ...`
    23 such rows were live before the escape was stripped.
    """
    esc = "\x1b[36;1m"
    line = ("2026-12-07T23:59:45.4969281Z " + esc
            + "  # ModuleNotFoundError when run by path (its own sys.path.insert is at")
    assert useful_line(line) is False
    assert "module_not_found" not in mine_log(line)

    coloured_error = ("2026-12-07T23:59:45.4969281Z " + esc
                      + "No module named 'fredapi'")
    hits = mine_log(coloured_error)
    assert hits["module_not_found"] == ["2026-12-07T23:59:45.4969281Z No module named 'fredapi'"]


def test_masked_step_count_reads_the_compact_key():
    """Stored steps are {"n", "c"}, not {"name", "conclusion"}.

    Reading `.get("conclusion")` off the stored shape is always None, which kept
    masked_step_failures at 0 for every job in the database.
    """
    from tools.gha_job_tracker import masked_step_count

    steps = [{"n": "Checkout", "c": "success"}, {"n": "Scan", "c": "failure"}]
    assert masked_step_count(steps, "success", 1, 1) == 1
    # API shape still works, in case a caller passes raw jobs.
    assert masked_step_count([{"name": "Scan", "conclusion": "failure"}],
                             "success", 1, 1) == 1
    # A failed job is not a *masked* failure.
    assert masked_step_count(steps, "failure", 1, 1) == 0
    # A step that failed in a superseded attempt is a flake, not a mask.
    assert masked_step_count(steps, "success", 1, 2) == 0


# --- reconciliation: a workflow whose file is gone must not stay live --------
#
# The Actions workflow list keeps returning a record for a file deleted or
# renamed `<name>.disabled` on the default branch, so collection's upserts kept
# those rows `state='active'` forever (16 rows, 5 with red runs that could never
# clear). These tests pin the fix: reconcile against the file set, never the
# workflow record; the row becomes `retired` and disappears from the report.


def _seed_workflow(store, path: str, state: str = "active") -> None:
    store.w("INSERT INTO workflows (path, name, state) VALUES (?,?,?)",
            (path, path.rsplit("/", 1)[-1], state))


def test_workflow_file_gone_is_retired_not_active_and_not_in_the_report(tmp_path):
    from tools.gha_job_tracker import Store, reconcile_workflows, write_report

    store = Store(tmp_path / "tracker.sqlite3")
    _seed_workflow(store, ".github/workflows/live.yml")
    _seed_workflow(store, ".github/workflows/gone.yml")
    store.w("INSERT INTO runs (run_id, path, status, conclusion, created_at)"
            " VALUES (?,?,?,?,?)",
            (1, ".github/workflows/gone.yml", "completed", "failure",
             "2026-12-08T00:00:00Z"))

    result = reconcile_workflows(store, {".github/workflows/live.yml"}, prune=False)

    assert result["retired"] == [".github/workflows/gone.yml"]
    states = dict(store.q("SELECT path, state FROM workflows"))
    assert states[".github/workflows/gone.yml"] == "retired"
    assert states[".github/workflows/live.yml"] == "active"

    out = tmp_path / "SUMMARY.md"
    write_report(store, out)
    text = out.read_text(encoding="utf-8")
    assert "gone.yml" not in text
    assert "Workflows: **1**" in text
    assert "- Workflows retired" in text and "**1**" in text


def test_reconcile_prunes_runs_jobs_and_findings_of_a_deleted_workflow(tmp_path):
    from tools.gha_job_tracker import Store, reconcile_workflows

    store = Store(tmp_path / "tracker.sqlite3")
    _seed_workflow(store, ".github/workflows/live.yml")
    _seed_workflow(store, ".github/workflows/gone.yml")
    store.w("INSERT INTO runs (run_id, path, status, conclusion, created_at)"
            " VALUES (?,?,?,?,?)",
            (7, ".github/workflows/gone.yml", "completed", "failure",
             "2026-12-08T00:00:00Z"))
    store.w("INSERT INTO run_jobs (job_id, run_id, name) VALUES (70, 7, 'build')")
    store.w("INSERT INTO findings (run_id, job_id, workflow, category, severity, sample)"
            " VALUES (7, 70, '.github/workflows/gone.yml', 'http_404', 'medium', 'x')")

    result = reconcile_workflows(store, {".github/workflows/live.yml"})

    assert result == {"retired": [".github/workflows/gone.yml"],
                      "pruned": 1, "runs": 1}
    assert store.q("SELECT COUNT(*) FROM workflows WHERE path=?",
                   (".github/workflows/gone.yml",))[0][0] == 0
    assert store.q("SELECT COUNT(*) FROM runs")[0][0] == 0
    assert store.q("SELECT COUNT(*) FROM run_jobs")[0][0] == 0
    assert store.q("SELECT COUNT(*) FROM findings")[0][0] == 0


def test_reconcile_with_no_trustworthy_file_set_changes_nothing(tmp_path):
    # An API failure must not be read as "every workflow was deleted".
    from tools.gha_job_tracker import Store, reconcile_workflows

    store = Store(tmp_path / "tracker.sqlite3")
    _seed_workflow(store, ".github/workflows/a.yml")
    assert reconcile_workflows(store, set())["pruned"] == 0
    assert store.q("SELECT state FROM workflows")[0][0] == "active"


def test_default_branch_paths_reads_files_and_rejects_a_partial_listing():
    from tools.gha_job_tracker import default_branch_workflow_paths

    class FakeApi:
        def __init__(self, payload):
            self.payload, self.calls = payload, []

        def get(self, path):
            self.calls.append(path)
            return self.payload

    entries = [{"name": f"wf{i}.yml", "type": "file"} for i in range(60)]
    entries += [{"name": "off.yml.disabled", "type": "file"},
                {"name": "sub", "type": "dir"}]
    api = FakeApi(entries)
    paths = default_branch_workflow_paths(api)
    assert paths is not None and len(paths) == 60
    assert ".github/workflows/wf0.yml" in paths
    assert ".github/workflows/off.yml.disabled" not in paths
    assert "contents/.github/workflows" in api.calls[0]

    # Truncated/error answer is refused, never treated as "all deleted".
    assert default_branch_workflow_paths(FakeApi(entries[:10])) is None
    assert default_branch_workflow_paths(FakeApi({"message": "rate limited"})) is None


def test_api_records_for_deleted_workflows_are_not_tracked():
    from tools.gha_job_tracker import trackable_paths

    by_path = {
        ".github/workflows/live.yml": {"path": ".github/workflows/live.yml"},
        # GitHub still lists a record for this path; no file exists on the branch.
        ".github/workflows/gone.yml": {"path": ".github/workflows/gone.yml"},
        "dynamic/dependabot/dependabot-updates": {
            "path": "dynamic/dependabot/dependabot-updates"},
    }
    out = trackable_paths(by_path, {".github/workflows/live.yml"})
    assert set(out) == {".github/workflows/live.yml",
                        "dynamic/dependabot/dependabot-updates"}
    # An unavailable file list must change nothing (fail safe).
    assert set(trackable_paths(by_path, None)) == set(by_path)
