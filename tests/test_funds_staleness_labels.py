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
