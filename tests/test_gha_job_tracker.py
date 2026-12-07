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


def test_upstream_mistag_is_flagged():
    line = TS + ("[WARNING] STOCKS#7 mistag override: pick 705 symbol=RIOT "
                 "upstream category=crypto but classifier=equity")
    assert "asset_class_mismatch" in cats(line)


def test_missing_macro_module_is_flagged():
    assert cats(TS + "fredapi failed for DTWEXBGS: No module named 'fredapi'") == [
        "module_not_found"]


def test_missing_input_file_is_flagged():
    line = TS + "  [WARN] Could not load active_picks.json: [Errno 2] No such file or directory: '/x'"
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
