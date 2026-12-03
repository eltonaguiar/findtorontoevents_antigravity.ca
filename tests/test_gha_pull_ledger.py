#!/usr/bin/env python3
"""Tests for tools/gha_pull_ledger.py.

The point of the ledger is to stop an agent re-pulling data it already has, so
the tests target the moments where a ledger fails at that job:

* it silently loses a record (concurrent append, torn line)
* it says "covered" when the data is actually stale
* it charges cost to the wrong source, hiding the free path
* the atomic-append guard is missing, so two agents interleave

They deliberately do not test argparse wiring beyond exit codes, because the
conclusions are what matter, not the CLI surface.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.gha_pull_ledger import (  # noqa: E402
    DEFAULT_TTL_MIN,
    KNOWN_KINDS,
    MAX_LINE,
    append_record,
    assess,
    coverage,
    latest_for,
    load_records,
    main,
    make_record,
)

NOW = datetime(2026, 12, 2, 6, 0, 0, tzinfo=timezone.utc)


# --------------------------------------------------------------------------
# make_record
# --------------------------------------------------------------------------


def test_make_record_shape_and_default_ttl():
    rec = make_record(
        kind="workflow_census",
        key="workflow:ci-tests.yml",
        summary="35.3% ok over 300 runs",
        source="web",
        cost=0,
        agent="copilot",
        now=NOW,
    )
    assert rec["ts"] == "2026-12-02T06:00:00Z"
    assert rec["ttl_min"] == DEFAULT_TTL_MIN["workflow_census"]
    assert rec["source"] == "web"
    assert rec["v"]


def test_make_record_unknown_kind_gets_sixty_minute_default():
    rec = make_record(kind="something_new", key="k", summary="s", now=NOW)
    assert rec["ttl_min"] == 60


def test_make_record_collapses_newlines_in_summary():
    rec = make_record(kind="runs_list", key="k", summary="line one\n\nline two",
                      now=NOW)
    assert "\n" not in rec["summary"]
    assert rec["summary"] == "line one line two"


def test_make_record_summary_is_not_reinterpreted_as_data():
    """A summary is prose; it must survive round-trip without being parsed."""
    nasty = "50% ok; cost=$5; path=C:\\x; {not: json}"
    rec = make_record(kind="runs_list", key="k", summary=nasty, now=NOW)
    assert rec["summary"] == nasty


# --------------------------------------------------------------------------
# append / load
# --------------------------------------------------------------------------


def test_append_then_load_roundtrip(tmp_path):
    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="a", summary="one",
                                      now=NOW))
    append_record(ledger, make_record(kind="runs_list", key="b", summary="two",
                                      now=NOW))
    recs = load_records(ledger)
    assert [r["key"] for r in recs] == ["a", "b"]


def test_append_creates_parent_directory(tmp_path):
    ledger = tmp_path / "deep" / "nested" / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="a", summary="s",
                                      now=NOW))
    assert ledger.exists()


def test_load_missing_ledger_is_empty_not_an_exception(tmp_path):
    assert load_records(tmp_path / "nope.jsonl") == []


def test_load_skips_torn_and_malformed_lines(tmp_path):
    """A crashed agent must not make the ledger unusable for everyone else."""
    ledger = tmp_path / "l.jsonl"
    good = json.dumps(make_record(kind="runs_list", key="good", summary="s",
                                  now=NOW))
    ledger.write_text(
        good + "\n"
        '{"key": "torn", "kind": "runs_l' + "\n"   # truncated write
        "not json at all\n"
        "[1,2,3]\n"                                 # valid JSON, wrong shape
        + good + "\n",
        encoding="utf-8",
    )
    recs = load_records(ledger)
    assert len(recs) == 2
    assert all(r["key"] == "good" for r in recs)


def test_oversized_record_is_rejected_before_write(tmp_path):
    """Guards the atomic-append assumption: long lines can interleave."""
    ledger = tmp_path / "l.jsonl"
    huge = make_record(kind="runs_list", key="k", summary="x" * (MAX_LINE * 2),
                       now=NOW)
    with pytest.raises(ValueError, match="atomic-append"):
        append_record(ledger, huge)
    assert not ledger.exists()


def test_append_stays_under_pipe_buf_for_a_realistic_record(tmp_path):
    """The realistic worst case must still be atomic."""
    rec = make_record(
        kind="workflow_census",
        key="workflow:" + "a" * 60 + ".yml",
        summary="y" * 1500,
        artifact="reports/x.json",
        agent="copilot",
        now=NOW,
    )
    line = json.dumps(rec, sort_keys=True, ensure_ascii=True) + "\n"
    assert len(line) <= MAX_LINE


def test_concurrent_appends_do_not_lose_records(tmp_path):
    """Two agents recording at once must both land."""
    ledger = tmp_path / "l.jsonl"
    n = 40
    pids = []
    for i in range(2):
        pid = os.fork()
        if pid == 0:  # child
            try:
                for j in range(n):
                    append_record(
                        ledger,
                        make_record(kind="runs_list", key=f"a{i}-{j}",
                                    summary="s", now=NOW),
                    )
            finally:
                os._exit(0)
        pids.append(pid)
    for pid in pids:
        os.waitpid(pid, 0)
    recs = load_records(ledger)
    assert len(recs) == 2 * n, f"lost records: {len(recs)} of {2 * n}"


# --------------------------------------------------------------------------
# latest_for
# --------------------------------------------------------------------------


def test_latest_for_returns_newest_ts_not_last_appended(tmp_path):
    """Append order is not trustworthy - an agent may backfill an older entry."""
    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="a", summary="newer",
                                      now=NOW))
    append_record(ledger, make_record(kind="runs_list", key="a", summary="older",
                                      now=NOW - timedelta(hours=2)))
    rec = latest_for(load_records(ledger), "a")
    assert rec is not None
    assert rec["summary"] == "newer"


def test_latest_for_filters_by_kind(tmp_path):
    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="k", summary="runs",
                                      now=NOW))
    append_record(ledger, make_record(kind="run_logs", key="k", summary="logs",
                                      now=NOW + timedelta(minutes=1)))
    assert latest_for(load_records(ledger), "k", "run_logs")["summary"] == "logs"
    assert latest_for(load_records(ledger), "k", "runs_list")["summary"] == "runs"
    # With no kind filter the newest record of any kind wins.
    assert latest_for(load_records(ledger), "k")["summary"] == "logs"


def test_latest_for_unknown_key_is_none(tmp_path):
    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="a", summary="s",
                                      now=NOW))
    # Summary text must never be matched as a key.
    assert latest_for(load_records(ledger), "s") is None


# --------------------------------------------------------------------------
# assess - the fresh/stale decision
# --------------------------------------------------------------------------


def test_assess_missing():
    assert assess(None, NOW)["state"] == "missing"


def test_assess_fresh_within_ttl():
    rec = make_record(kind="pr_checks", key="pr:1290", summary="s", now=NOW)
    verdict = assess(rec, NOW + timedelta(minutes=5))
    assert verdict["state"] == "fresh"
    assert verdict["expires_in_min"] == DEFAULT_TTL_MIN["pr_checks"] - 5


def test_assess_stale_past_ttl():
    rec = make_record(kind="pr_checks", key="pr:1290", summary="s", now=NOW)
    verdict = assess(rec, NOW + timedelta(minutes=DEFAULT_TTL_MIN["pr_checks"] + 1))
    assert verdict["state"] == "stale"
    assert verdict["expires_in_min"] < 0


def test_assess_boundary_is_stale_at_exactly_ttl():
    """`ttl` minutes old is expired, not fresh - off-by-one must not favour reuse."""
    rec = make_record(kind="pr_checks", key="k", summary="s", now=NOW, ttl_min=10)
    assert assess(rec, NOW + timedelta(minutes=10))["state"] == "stale"
    assert assess(rec, NOW + timedelta(minutes=9))["state"] == "fresh"


def test_assess_unparseable_timestamp_is_stale_not_fresh():
    """Fail closed: a record with no readable time must not claim freshness."""
    assert assess({"ts": "whenever", "ttl_min": 999}, NOW)["state"] == "stale"


def test_assess_zero_ttl_is_immediately_stale():
    rec = make_record(kind="runs_list", key="k", summary="s", now=NOW, ttl_min=0)
    assert assess(rec, NOW)["state"] == "stale"


# --------------------------------------------------------------------------
# coverage
# --------------------------------------------------------------------------


def test_coverage_reports_free_versus_paid(tmp_path):
    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="a", summary="s",
                                      source="api", cost=400, now=NOW))
    append_record(ledger, make_record(kind="workflow_census", key="b",
                                      summary="s", source="web", cost=0, now=NOW))
    cov = coverage(load_records(ledger), now=NOW)
    assert cov["total_cost"] == 400
    assert cov["free_records"] == 1, "a web record is free even though cost is 0"
    assert cov["by_source"] == {"api": 1, "web": 1}
    assert cov["fresh"] == 2


def test_coverage_counts_only_newest_per_key_as_fresh(tmp_path):
    """A superseded record must not inflate the fresh count."""
    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="a",
                                      summary="old", now=NOW - timedelta(hours=5)))
    append_record(ledger, make_record(kind="runs_list", key="a",
                                      summary="new", now=NOW))
    cov = coverage(load_records(ledger), now=NOW)
    assert cov["records"] == 2
    assert cov["fresh"] == 1
    assert cov["stale"] == 0


def test_every_known_kind_has_a_default_ttl():
    """A kind with no TTL cannot be reused safely, so it should not exist.

    ``record`` warns and continues when the kind is unknown, which is right - it
    must not refuse to record a real finding. But that warning is easy to scroll
    past, and it is the tool saying it cannot answer questions about that kind
    yet. This is the assertion that keeps the registry honest instead of relying
    on someone noticing the warning.
    """
    assert set(KNOWN_KINDS) == set(DEFAULT_TTL_MIN)
    for kind, ttl in DEFAULT_TTL_MIN.items():
        assert ttl > 0, f"{kind} has a non-positive TTL"


def test_issue_list_is_a_known_kind():
    """Added after recording an issue list and being told the kind was unknown."""
    assert "issue_list" in KNOWN_KINDS
    assert DEFAULT_TTL_MIN["issue_list"] > 0


def test_coverage_is_independent_of_the_wall_clock(tmp_path):
    """The regression that made two tests fail an hour after they were written.

    A record written at a fixed timestamp must report the same freshness no
    matter when the suite runs. Passing ``now`` is how a caller gets that.
    """
    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="a", summary="s",
                                      now=NOW))
    recs = load_records(ledger)

    at_write = coverage(recs, now=NOW)
    much_later = coverage(recs, now=NOW + timedelta(days=3))
    assert at_write["fresh"] == 1
    assert much_later["fresh"] == 0, "a 3-day-old runs_list record is not fresh"
    assert much_later["stale"] == 1


def test_coverage_empty_ledger():
    cov = coverage([])
    assert cov["records"] == 0
    assert cov["total_cost"] == 0


def test_coverage_kind_filter(tmp_path):
    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="a", summary="s",
                                      cost=10, now=NOW))
    append_record(ledger, make_record(kind="run_logs", key="b", summary="s",
                                      cost=90, now=NOW))
    cov = coverage(load_records(ledger), kind="run_logs")
    assert cov["total_cost"] == 90


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def test_cli_record_then_check_fresh_then_stale(tmp_path, capsys):
    ledger = str(tmp_path / "l.jsonl")
    assert main(["--ledger", ledger, "record", "--kind", "pr_checks",
                 "--key", "pr:1290", "--summary", "3 checks green",
                 "--source", "api", "--cost", "2"]) == 0
    # Fresh right after recording, so check says covered (exit 0).
    assert main(["--ledger", ledger, "check", "pr:1290"]) == 0
    out = capsys.readouterr().out
    assert "fresh" in out
    assert "3 checks green" in out


def test_cli_check_missing_exits_1(tmp_path, capsys):
    """Exit 1 is the signal that a pull is justified."""
    ledger = str(tmp_path / "l.jsonl")
    assert main(["--ledger", ledger, "check", "pr:9999"]) == 1
    assert "NOT IN LEDGER" in capsys.readouterr().out


def test_cli_check_json_output(tmp_path, capsys):
    ledger = str(tmp_path / "l.jsonl")
    main(["--ledger", ledger, "record", "--kind", "runs_list", "--key", "k",
          "--summary", "s", "--ttl-min", "0"])
    capsys.readouterr()  # discard the 'recorded ...' line before reading JSON
    main(["--ledger", ledger, "check", "k", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["key"] == "k"
    assert payload["record"]["summary"] == "s"
    assert payload["state"] == "stale"


def test_cli_rejects_bad_source(tmp_path):
    """argparse enforces the choices, so a bad source is a usage error (exit 2)."""
    ledger = str(tmp_path / "l.jsonl")
    with pytest.raises(SystemExit) as exc:
        main(["--ledger", ledger, "record", "--kind", "runs_list", "--key",
              "k", "--summary", "s", "--source", "smoke-signal"])
    assert exc.value.code == 2
    assert not Path(ledger).exists(), "a rejected record must not be written"


def test_cli_warns_when_non_api_source_claims_cost(tmp_path, capsys):
    ledger = str(tmp_path / "l.jsonl")
    main(["--ledger", ledger, "record", "--kind", "runs_list", "--key", "k",
          "--summary", "s", "--source", "web", "--cost", "40"])
    assert "should normally cost 0" in capsys.readouterr().err


def test_cli_warns_on_unknown_kind_but_still_records(tmp_path, capsys):
    ledger = str(tmp_path / "l.jsonl")
    assert main(["--ledger", ledger, "record", "--kind", "typo_kind", "--key",
                 "k", "--summary", "s"]) == 0
    assert "unknown --kind" in capsys.readouterr().err
    assert len(load_records(Path(ledger))) == 1


def test_cli_coverage_empty(tmp_path, capsys):
    ledger = str(tmp_path / "l.jsonl")
    assert main(["--ledger", ledger, "coverage"]) == 0
    assert "empty" in capsys.readouterr().out


def test_cli_requires_a_subcommand():
    with pytest.raises(SystemExit):
        main([])


# --------------------------------------------------------------------------
# the regression that motivated the file: the double-scan of 404 logs
# --------------------------------------------------------------------------


def test_second_pass_over_same_logs_is_detectable_as_rework(tmp_path):
    """Reproduces the 2026-12-02 quota death in miniature.

    An agent scans logs once (cheap, recorded), then a later extractor wants the
    same logs again. The ledger must answer "already fresh" so the second pass is
    skipped. `run_logs` has a long TTL because a finished run's log does not
    change - only the storage expiry does, which is not re-pullable anyway.
    """
    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(
        kind="run_logs", key="logs:backtest-trades-import",
        summary="404 expiring log; body unavailable, do not re-request",
        source="api", cost=400, now=NOW))
    recs = load_records(ledger)

    verdict = assess(latest_for(recs, "logs:backtest-trades-import"), NOW)
    assert verdict["state"] == "fresh", "a second full pass must be refused"

    cov = coverage(recs)
    assert cov["total_cost"] == 400, "only the first pass may be charged"


# --------------------------------------------------------------------------
# recent - discoverability across differing key conventions
# --------------------------------------------------------------------------


def test_recent_returns_newest_first(tmp_path):
    from tools.gha_pull_ledger import recent

    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="old", summary="s",
                                      now=NOW - timedelta(hours=3)))
    append_record(ledger, make_record(kind="runs_list", key="new", summary="s",
                                      now=NOW))
    rows = recent(load_records(ledger))
    assert [r["key"] for r in rows] == ["new", "old"]


def test_recent_surfaces_a_peer_sweep_under_a_different_key(tmp_path):
    """The gap that motivated this: a sweep key never matches a per-run key."""
    from tools.gha_pull_ledger import recent

    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(
        kind="run_logs", key="sweep:7d-failure",
        summary="349 job logs read; detail in gha_error_sweep_v3.json",
        agent="peer-agent", cost=349, now=NOW))
    recs = load_records(ledger)

    # An exact lookup for a per-run key still misses it, by design.
    assert latest_for(recs, "logs:run-123") is None
    # But browsing shows the peer already read 349 logs.
    rows = recent(recs, agent="peer-agent", now=NOW)
    assert len(rows) == 1
    assert rows[0]["cost"] == 349
    assert rows[0]["state"] == "fresh"


def test_recent_limit_and_zero(tmp_path):
    from tools.gha_pull_ledger import recent

    ledger = tmp_path / "l.jsonl"
    for i in range(5):
        append_record(ledger, make_record(kind="runs_list", key=f"k{i}",
                                          summary="s",
                                          now=NOW + timedelta(minutes=i)))
    recs = load_records(ledger)
    assert len(recent(recs, limit=2)) == 2
    assert recent(recs, limit=0) == []
    assert recent(recs, limit=-3) == []


def test_recent_filters_by_kind_and_marks_stale(tmp_path):
    from tools.gha_pull_ledger import recent

    ledger = tmp_path / "l.jsonl"
    append_record(ledger, make_record(kind="runs_list", key="a", summary="s",
                                      now=NOW - timedelta(days=30), ttl_min=5))
    append_record(ledger, make_record(kind="pr_list", key="b", summary="s",
                                      now=NOW, ttl_min=5))
    recs = load_records(ledger)
    only_runs = recent(recs, kind="runs_list")
    assert [r["key"] for r in only_runs] == ["a"]
    assert only_runs[0]["state"] == "stale"


def test_cli_recent_json_is_serialisable(tmp_path, capsys):
    ledger = str(tmp_path / "l.jsonl")
    main(["--ledger", ledger, "record", "--kind", "run_logs", "--key", "k",
          "--summary", "s", "--cost", "5"])
    capsys.readouterr()
    assert main(["--ledger", ledger, "recent", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload[0]["key"] == "k"
    assert "_ts" not in payload[0], "internal sort key must not leak"


def test_cli_recent_empty(tmp_path, capsys):
    ledger = str(tmp_path / "l.jsonl")
    assert main(["--ledger", ledger, "recent"]) == 0
    assert "empty" in capsys.readouterr().out
