"""The headline WR/PF must publish what it covers, not just its denominator.

2026-12-08: ``summary.headline_covers_closed_pct`` (then 60.33%) existed only in
the JSON payload - a reader of /audit saw a headline win rate computed on 9,558
of 15,844 closed rows with no indication that 39.7% sat outside it. These tests
hold the badge to being payload-driven (never a pasted percentage) and hold the
excluded-cohort mix to the class skew that keeps the badge from being another
half-truth ("40% excluded" reads like a random 40%; it is ~82% CRYPTO).

Per CLAUDE.md the dashboard generator is NEVER executed in tests - the generator
checks here are source-text checks, and the mix maths is exercised through
``audit_trail.headline_basis.excluded_mix`` (pure stdlib).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from audit_trail.headline_basis import excluded_mix

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "audit_dashboard" / "template.html"
INDEX = ROOT / "audit_dashboard" / "index.html"
GENERATOR = ROOT / "audit_trail" / "dashboard_generator.py"

# Rendered by the coverage badge; every one of these must come off summary.*
SUMMARY_FIELDS = (
    "headline_covers_closed_pct",
    "headline_denominator",
    "headline_basis",
    "closed_excluded_mix",
)


def _read(path: Path) -> str:
    if not path.exists():
        pytest.skip(f"missing: {path}")
    return path.read_text(encoding="utf-8", errors="replace")


@pytest.fixture(scope="module")
def template_text() -> str:
    return _read(TEMPLATE)


@pytest.fixture(scope="module")
def index_text() -> str:
    return _read(INDEX)


@pytest.fixture(scope="module")
def generator_text() -> str:
    return _read(GENERATOR)


# -- The page reads the coverage numbers off the payload ----------------------
@pytest.mark.parametrize("field", SUMMARY_FIELDS)
def test_template_reads_summary_field(template_text: str, field: str) -> None:
    assert f"s.{field}" in template_text, (
        f"template.html does not read summary.{field} - the coverage badge is "
        f"either missing or not driven by the payload."
    )


def test_badge_is_rendered_next_to_wr_and_pf(template_text: str) -> None:
    # Win Rate + Profit Factor cards each carry the same badge.
    assert template_text.count("sub: _headlineCoverageBadge") == 2, (
        "the coverage badge must sit on both the Win Rate and Profit Factor "
        "cards - the headline is WR *and* PF, not just one of them."
    )


def test_basis_string_is_one_hover_away(template_text: str) -> None:
    # headline_basis is folded into the badge title and the WR card tooltip.
    assert "'Headline basis: ' + _headlineBasis" in template_text
    assert "title=\"' + _headlineCoverageTip" in template_text


def test_excluded_class_mix_is_stated_not_implied(template_text: str) -> None:
    # The badge must not imply a random exclusion: the CRYPTO skew ships with it.
    assert "crypto_pct" in template_text
    assert "class mix is not the book" in template_text


# -- The badge can measure the mix itself, not just quote the generator ------
@pytest.mark.parametrize("path", [TEMPLATE, INDEX], ids=["template", "index"])
def test_badge_falls_back_to_the_payloads_own_cohort_rows(path: Path) -> None:
    # 2026-12-08 live: summary.closed_excluded_mix is null until the next
    # generator run ships it, but the payload already carries the raw cohorts
    # (D._excluded_cohort_rows). Without this fallback the live badge would state
    # the coverage % and say nothing about the class skew - a half-truth again.
    text = _read(path)
    assert "D._excluded_cohort_rows" in text, (
        "the coverage tooltip has no way to measure the excluded class mix "
        "before summary.closed_excluded_mix ships."
    )
    assert "const _mixFromCohorts" in text
    assert ": _mixFromCohorts();" in text, "the fallback is defined but never used."
    # Dedupe key must match audit_trail.headline_basis.excluded_mix, or the two
    # paths report different percentages for the same payload.
    assert "[r.symbol, r.asset_class, r.direction, r.pnl_pct, r.closed_at, r.won]" in text
    # Same rounding as the generator (2dp for shares, 4dp for the mean).
    assert "Math.round(10000 * cryptoN / n) / 100" in text
    assert "Math.round(10000 * neg / np) / 100" in text


# -- Never hard-code the percentage ------------------------------------------
@pytest.mark.parametrize("path", [TEMPLATE, INDEX], ids=["template", "index"])
def test_no_pasted_coverage_percentage(path: Path) -> None:
    text = _read(path)
    # These are the two measured values this badge was specced against; either
    # one appearing as a literal means someone pasted today's number.
    for frozen in ("60.33", "60.61", "39.74"):
        assert frozen not in text, (
            f"{path.name} contains the literal {frozen!r}; the coverage % must be "
            f"computed from summary.headline_covers_closed_pct, not pasted."
        )
    # The badge text must interpolate the computed variable, not a constant.
    start = text.index("const _headlineCoverPct")
    end = text.index("const _headlineWrTip", start)
    block = text[start:end]
    assert "fmt(_headlineCoverPct" in block
    assert "s.headline_covers_closed_pct" in block


# -- The deployed artifact carries the same badge ----------------------------
def test_index_ships_the_badge(index_text: str) -> None:
    # index.html is what FTP publishes; a template-only edit never reaches users.
    assert "sub: _headlineCoverageBadge" in index_text
    assert ".stat-card .headline-coverage" in index_text


# -- Generator publishes the mix the badge explains --------------------------
def test_generator_emits_excluded_mix(generator_text: str) -> None:
    assert '"closed_excluded_mix": _closed_excluded_mix,' in generator_text
    assert "_excluded_mix_fn(_excluded_cohort_rows)" in generator_text


# -- Mix maths (pure function) -----------------------------------------------
def _row(symbol: str, cls: str, pnl):
    return {
        "symbol": symbol,
        "asset_class": cls,
        "direction": "LONG",
        "pnl_pct": pnl,
        "won": (pnl or 0) > 0,
        "closed_at": f"2026-12-0{len(symbol) % 8 + 1}T00:00:00+00:00",
    }


def test_mix_dedupes_a_row_shared_by_two_cohorts() -> None:
    a = _row("BTCUSDT", "CRYPTO", -2.0)
    b = _row("AAPL", "EQUITY", 3.0)
    out = excluded_mix({"integrity_excluded": [a, b], "auto_expired": [dict(a)]})
    # The copied row must not be counted twice (memberships were 3, rows are 2).
    assert out["n_rows"] == 2
    assert out["by_class"] == {"CRYPTO": 1, "EQUITY": 1}


def test_mix_reports_crypto_skew() -> None:
    rows = [_row(f"SYM{i}USDT", "CRYPTO", 1.0) for i in range(3)]
    rows.append(_row("MSFT", "EQUITY", 1.0))
    out = excluded_mix({"enum": rows})
    assert out["crypto_n"] == 3
    assert out["crypto_pct"] == pytest.approx(75.0)


def test_mix_reports_negative_share_and_mean() -> None:
    rows = [_row("AAA", "EQUITY", -4.0), _row("BBB", "EQUITY", 5.0)]
    out = excluded_mix({"enum": rows})
    assert out["negative_pct"] == pytest.approx(50.0)
    assert out["mean_pnl_pct"] == pytest.approx(0.5)


def test_mix_degenerate_payloads_are_explicit() -> None:
    for empty in ({}, None, {"enum": []}):
        out = excluded_mix(empty)
        assert out["available"] is False
        assert out["n_rows"] == 0
        assert out["crypto_pct"] is None
        assert out["negative_pct"] is None


def test_tooltip_is_built_after_cardtips(template_text: str) -> None:
    # 2026-12-08 live defect: _headlineWrTip read cardTips ~13KB before its
    # `const cardTips = {` declaration inside renderSummary. That is a
    # temporal-dead-zone ReferenceError, so the entire #summary-cards grid
    # rendered 0 cards on findtorontoevents.ca/audit — the headline WR/PF was
    # not visible at all, badge or no badge.
    decl = template_text.index("const cardTips = {")
    tip = template_text.index("const _headlineWrTip")
    cards = template_text.index("const cards = [")
    assert decl < tip < cards, (
        "renderSummary must declare cardTips before _headlineWrTip is built and "
        "before the cards array reads it, or the summary grid throws."
    )
