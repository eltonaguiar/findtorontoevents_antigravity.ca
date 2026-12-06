"""Regression guard for the AsterDEX cron/guard pairing.

#1521 rewrote `github.event.schedule` guards to "match the declared crons" and got
the direction wrong for this workflow: `trade` was changed from "not the midnight
slot" to `!= '12 * * * *'`, which is the *hourly* slot, so `trade` was skipped every
hour and `daily-summary` — whose guard matched that same hourly string but which
`needs: trade` — was skipped with it. Ten consecutive runs, both jobs skipped.

These tests pin the two properties that were broken, not the exact strings, so a
future cron rename is still caught:
  * no declared cron may be excluded by the job that is supposed to run on it;
  * at every declared cron, at least one job must be eligible to run.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

WORKFLOW = Path(__file__).resolve().parent.parent / ".github/workflows/asterdex-paper-trading.yml"


@pytest.fixture(scope="module")
def doc():
    assert WORKFLOW.exists(), f"missing {WORKFLOW}"
    return yaml.safe_load(WORKFLOW.read_text())


def _triggers(doc):
    return doc.get("on", doc.get(True))


def _crons(doc):
    return [c["cron"].strip() for c in _triggers(doc)["schedule"]]


def _is_midnight(cron: str) -> bool:
    """A midnight slot has a fixed minute and a fixed hour (any DOW/DOM)."""
    parts = cron.split()
    return len(parts) == 5 and parts[0].isdigit() and parts[1].isdigit() and parts[1] == "0"


def _guard(doc, job: str) -> str:
    return " ".join(str(doc["jobs"][job].get("if", "")).split())


def test_trade_runs_on_the_hourly_slot_and_skips_only_midnight(doc):
    midnight = [c for c in _crons(doc) if _is_midnight(c)]
    assert len(midnight) == 1, f"expected exactly one midnight cron, got {midnight}"
    guard = _guard(doc, "trade")

    # The exclusion, if any, must name the midnight slot — never the frequent one.
    excluded = re.findall(r"!=\s*'([^']+)'", guard)
    for cron in excluded:
        assert cron in _crons(doc), f"trade excludes undeclared cron {cron!r}"
        assert _is_midnight(cron), (
            f"trade excludes the non-midnight cron {cron!r}; that skips the job on "
            f"its own hourly slot (the #1521 inversion)"
        )
    assert excluded == midnight, f"trade should exclude only {midnight}, excludes {excluded}"


def test_daily_summary_targets_midnight_and_ignores_a_skipped_dependency(doc):
    midnight = [c for c in _crons(doc) if _is_midnight(c)][0]
    guard = _guard(doc, "daily-summary")

    assert f"'{midnight}'" in guard, f"daily-summary should key on {midnight!r}, guard is {guard!r}"
    # `needs: trade` + trade skipped at midnight => skipped unless always() is present.
    assert doc["jobs"]["daily-summary"].get("needs") == "trade"
    assert "always()" in guard, (
        "daily-summary needs `always()`: trade is skipped at midnight, and `needs:` "
        "defaults to success(), which a skipped dependency fails"
    )


def test_every_declared_cron_has_a_job_that_can_run_on_it(doc):
    """The failure mode: a cron fires and every job filters itself out ('skipped')."""
    midnight = [c for c in _crons(doc) if _is_midnight(c)][0]
    trade_guard, summary_guard = _guard(doc, "trade"), _guard(doc, "daily-summary")

    def trade_eligible(cron: str) -> bool:
        excluded = re.findall(r"!=\s*'([^']+)'", trade_guard)
        return cron not in excluded

    def summary_eligible(cron: str) -> bool:
        return f"'{cron}'" in summary_guard

    for cron in _crons(doc):
        assert trade_eligible(cron) or summary_eligible(cron), (
            f"cron {cron!r} fires but neither job is eligible — every run would be "
            f"reported 'skipped' (trade={trade_guard!r}, summary={summary_guard!r})"
        )
    # And the hourly slot must actually trade, not just "something runs".
    hourly = [c for c in _crons(doc) if c != midnight]
    assert hourly, "expected an hourly cron besides midnight"
    for cron in hourly:
        assert trade_eligible(cron), f"trade is skipped on its own slot {cron!r}"
