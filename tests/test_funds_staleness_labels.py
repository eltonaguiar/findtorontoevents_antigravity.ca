"""R2 hub-sanitization tests: staleness labels in audit_dashboard/funds.html.

Rule R2: FRESH (<7d), STALE (7-30d), EXPIRED (>30d, hidden from the LIVE list
but visible in an expired section), and an explicit UNKNOWN AGE label when a
pick has no usable timestamp (replacing the old 999h sentinel, which rendered
as "41.6d ago").

The classification helpers (computePickAge / classifyPickAge / formatPickAge)
are pure JS inside funds.html; these tests extract them and execute the exact
page code under node, so they fail if the page logic drifts. They also assert
the static wiring: EXPIRED leaves the LIVE list, fresh-pick gates reject
unknown age, and the expired container exists.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FUNDS = REPO_ROOT / "audit_dashboard" / "funds.html"

HELPER_NAMES = ("computePickAge", "classifyPickAge", "formatPickAge", "fmt")


def _funds_source() -> str:
    assert FUNDS.exists(), f"funds.html missing at {FUNDS}"
    return FUNDS.read_text(encoding="utf-8")


def _extract_helpers(source: str) -> str:
    """Pull the named top-level function declarations out of the inline script."""
    chunks = []
    for name in HELPER_NAMES:
        m = re.search(rf"^function {name}\b.*?^\}}", source, re.S | re.M)
        assert m, f"function {name} not found in funds.html"
        chunks.append(m.group(0))
    return "\n\n".join(chunks)


@pytest.fixture(scope="module")
def js_helpers(tmp_path_factory: pytest.TempPathFactory) -> str:
    path = tmp_path_factory.mktemp("funds_helpers") / "helpers.js"
    path.write_text(_extract_helpers(_funds_source()), encoding="utf-8")
    return str(path)


def _run_js(js_helpers: str, body: str):
    node = shutil.which("node")
    pytest.skip("node not available; cannot execute funds.html helpers") if node is None else None
    script = f"{open(js_helpers, encoding='utf-8').read()}\n{body}\n"
    proc = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, timeout=60, check=False
    )
    assert proc.returncode == 0, f"node failed:\n{proc.stderr}\nscript:\n{script[:2000]}"
    return json.loads(proc.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------------------
# classifyPickAge boundaries (age in hours -> days)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("age_hours", "expected"),
    [
        (0, "FRESH"),
        (1, "FRESH"),
        (24, "FRESH"),
        (7 * 24 - 1, "FRESH"),       # just under 7d
        (7 * 24, "STALE"),           # exactly 7d -> STALE
        (7 * 24 + 1, "STALE"),
        (15 * 24, "STALE"),
        (30 * 24, "STALE"),          # exactly 30d -> STALE (EXPIRED is >30d)
        (30 * 24 + 1, "EXPIRED"),    # just over 30d
        (90 * 24, "EXPIRED"),
        (196 * 24, "EXPIRED"),       # oldest picks in the current payload
        (None, "UNKNOWN"),           # unknown age != 999 sentinel
    ],
)
def test_classify_pick_age_boundaries(js_helpers, age_hours, expected):
    age_js = "null" if age_hours is None else str(age_hours)
    out = _run_js(js_helpers, f"console.log(JSON.stringify(classifyPickAge({age_js})))")
    assert out == expected


def test_classify_pick_age_nan_is_unknown(js_helpers):
    out = _run_js(js_helpers, "console.log(JSON.stringify(classifyPickAge(NaN)))")
    assert out == "UNKNOWN"


# ---------------------------------------------------------------------------
# computePickAge: missing / unparseable timestamp -> null (never 999)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "pick_json",
    [
        "{}",
        '{"timestamp": null}',
        '{"timestamp": ""}',
        '{"opened_at": null, "created_at": null}',
        '{"timestamp": "not-a-date"}',
    ],
)
def test_compute_pick_age_unknown_is_null(js_helpers, pick_json):
    out = _run_js(
        js_helpers,
        f"console.log(JSON.stringify(computePickAge({pick_json})))",
    )
    assert out is None


def test_compute_pick_age_recent_timestamp(js_helpers):
    out = _run_js(
        js_helpers,
        "const ts = new Date(Date.now() - 2*3600000).toISOString();"
        "console.log(JSON.stringify(computePickAge({timestamp: ts})))",
    )
    assert out is not None and 1.5 < out < 2.5
    assert classify_via_js(js_helpers, out) == "FRESH"


def test_compute_pick_age_old_timestamp_classifies_expired(js_helpers):
    out = _run_js(
        js_helpers,
        "const ts = new Date(Date.now() - 45*86400000).toISOString();"
        "console.log(JSON.stringify(computePickAge({opened_at: ts})))",
    )
    assert out is not None and 44 * 24 < out < 46 * 24
    assert classify_via_js(js_helpers, out) == "EXPIRED"


def classify_via_js(js_helpers: str, age_hours: float) -> str:
    return _run_js(
        js_helpers, f"console.log(JSON.stringify(classifyPickAge({age_hours})))"
    )


# ---------------------------------------------------------------------------
# formatPickAge: explicit UNKNOWN AGE label, no sentinel arithmetic
# ---------------------------------------------------------------------------

def test_format_pick_age_unknown_label(js_helpers):
    out = _run_js(js_helpers, "console.log(JSON.stringify(formatPickAge(null)))")
    assert out == "UNKNOWN AGE"


@pytest.mark.parametrize(
    ("age_hours", "expected"),
    [(0.5, "30m"), (5, "5.0h"), (48, "2.0d"), (196 * 24, "196.0d")],
)
def test_format_pick_age_known(js_helpers, age_hours, expected):
    out = _run_js(
        js_helpers, f"console.log(JSON.stringify(formatPickAge({age_hours})))"
    )
    assert out == expected


# ---------------------------------------------------------------------------
# Static wiring in funds.html
# ---------------------------------------------------------------------------

def test_no_age_sentinel_returns():
    source = _funds_source()
    assert "if (!ts) return 999" not in source
    assert "return 999;" not in source


def test_expired_excluded_from_live_but_rendered():
    source = _funds_source()
    assert "p._ageClass !== 'EXPIRED'" in source          # LIVE filter
    assert "expiredSectionHTML(expiredPicks)" in source       # expired section render
    assert 'id="expired-picks-container"' in source           # container in the tab


def test_unknown_age_fails_freshness_gates():
    source = _funds_source()
    # Best-Crypto preset (<12h) and Top-10 (<24h) must reject unknown age rather
    # than treating null comparisons as fresh.
    assert "p._age == null || p._age > 12" in source
    assert "p._age != null && p._age < 24" in source


def test_old_flat_rule_keeps_unknown_age_visible():
    source = _funds_source()
    assert "p._age != null && p._age > 48" in source


def test_pick_age_chip_renders_all_classes():
    source = _funds_source()
    assert "function pickAgeChip" in source
    assert "UNKNOWN AGE" in source
    assert "EXPIRED" in source and "STALE" in source and "FRESH" in source


# ---------------------------------------------------------------------------
# End-to-end: writer payload (tools/live_pnl_tracker.build) -> page helper
#
# Regression for the R2 caveat on #2473: the picks payload carried no
# timestamp/opened_at/created_at, so every pick classified UNKNOWN AGE.
# build() now emits opened_at (from picks_now_tracker.generated_at,
# ISO-8601 UTC) plus the top-level generated_at. These tests run the real
# writer against fake DB rows and feed its picks through the exact page
# helpers with Date.now pinned, so FRESH/STALE/EXPIRED are verified
# end-to-end rather than assumed.
# ---------------------------------------------------------------------------

NOW_ISO = "2026-12-19T12:00:00+00:00"


def _writer_payload(monkeypatch, ages_days):
    """Build a real payload via live_pnl_tracker.build() with fake rows.

    ages_days: list of (symbol, age_in_days_before_NOW). Returns the payload.
    """
    from datetime import datetime, timedelta, timezone

    import tools.live_pnl_tracker as lpt

    now = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
    rows = []
    prices = {}
    for i, (symbol, age_days) in enumerate(ages_days, start=1):
        generated = now - timedelta(days=age_days)
        rows.append({
            "id": i, "symbol": symbol, "asset_class": "ETF",
            "direction": "LONG", "entry_price": 100.0,
            "generated_at": generated,
            "suggested_tp": 110.0, "suggested_sl": 95.0, "score": 1.0,
        })
        prices[symbol] = (101.0, "test")

    class _Cursor:
        def __init__(self, conn):
            self.conn = conn

        def execute(self, sql, params=None):
            pass

        def fetchall(self):
            return rows

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    class _Conn:
        def __init__(self):
            self.closed = False

        def cursor(self):
            return _Cursor(self)

        def commit(self):
            pass

        def close(self):
            self.closed = True

    conns = [_Conn(), _Conn()]
    monkeypatch.setattr(lpt, "_connect", lambda: conns.pop(0))
    monkeypatch.setattr(lpt, "ensure_columns", lambda conn: None)
    monkeypatch.setattr(
        lpt, "fetch_price", lambda symbol, asset_class: prices[symbol]
    )
    monkeypatch.setattr(lpt, "dedupe_open_rows", lambda r: r)
    monkeypatch.setattr(
        lpt, "_apply_updates", lambda conn, updates, connect=None: len(updates)
    )
    return lpt.build(apply_db=False)


def _classify_payload_picks(js_helpers, payload):
    """Feed writer picks through the exact page helpers at pinned now."""
    picks_json = json.dumps(payload["picks"])
    body = (
        f"const _realNow = Date.now; Date.now = () => Date.parse({json.dumps(NOW_ISO)});\n"
        f"const picks = {picks_json};\n"
        "const out = picks.map(p => classifyPickAge(computePickAge(p)));\n"
        "Date.now = _realNow;\n"
        "console.log(JSON.stringify(out))"
    )
    return _run_js(js_helpers, body)


def test_writer_payload_classifies_fresh_stale_expired(monkeypatch, js_helpers):
    payload = _writer_payload(
        monkeypatch,
        [("FRESH1", 1), ("STALE1", 10), ("EXPIRED1", 45), ("OLD90", 90)],
    )
    assert payload["generated_at"]
    for pick in payload["picks"]:
        assert pick["opened_at"] and pick["opened_at"].endswith("+00:00")
        assert pick["generated_at"]  # legacy field preserved
    assert _classify_payload_picks(js_helpers, payload) == [
        "FRESH", "STALE", "EXPIRED", "EXPIRED",
    ]


def test_writer_payload_boundary_ages(monkeypatch, js_helpers):
    # 6d FRESH, exactly 7d STALE, exactly 30d STALE, 31d EXPIRED (page rule:
    # FRESH <7d, STALE 7-30d inclusive, EXPIRED >30d).
    payload = _writer_payload(
        monkeypatch,
        [("D6", 6), ("D7", 7), ("D30", 30), ("D31", 31)],
    )
    assert _classify_payload_picks(js_helpers, payload) == [
        "FRESH", "STALE", "STALE", "EXPIRED",
    ]


def test_legacy_payload_without_opened_at_still_unknown(js_helpers):
    # Pre-fix payload shape (only generated_at per pick): must stay UNKNOWN,
    # proving the classification above comes from the new opened_at field.
    legacy = {"picks": [{"symbol": "SPY", "generated_at": "2026-12-18 01:41:33"}]}
    assert _classify_payload_picks(js_helpers, legacy) == ["UNKNOWN"]
