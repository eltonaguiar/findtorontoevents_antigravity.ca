"""R3 badge-criteria wiring guards (hub sanitization audit 2026-12-19).

Behaviour is covered by tests/hub_badge_criteria.test.js (node, exact page
helpers). This file pins the wiring so the display paths cannot silently
revert to unearned badges:
- funds.html: the three pick badge pills render badgeLabelForTier output
  (UNRATED when measured evidence is missing), never the raw trust tier.
- picks-now.html: the card badge comes from pickNowBadge (rvol only picks
  WHICH badge a qualified pick earns) and the old inline rvol ternary is gone.
- Both pages carry the same R3 thresholds (n>=10, WR>=50, PF>=1.0).
"""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FUNDS = ROOT / "audit_dashboard" / "funds.html"
PICKS_NOW = ROOT / "audit_dashboard" / "picks-now.html"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_node_badge_helper_suite_passes():
    result = subprocess.run(
        ["node", "tests/hub_badge_criteria.test.js"],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_thresholds_identical_on_both_pages():
    def thresholds(path: Path):
        text = _text(path)
        vals = {}
        for name in ("BADGE_MIN_N", "BADGE_MIN_WR_PCT", "BADGE_MIN_PF"):
            m = re.search(rf"const {name} = ([\d.]+);", text)
            assert m, f"{name} missing in {path.name}"
            vals[name] = float(m.group(1))
        return vals

    assert thresholds(FUNDS) == thresholds(PICKS_NOW) == {
        "BADGE_MIN_N": 10.0, "BADGE_MIN_WR_PCT": 50.0, "BADGE_MIN_PF": 1.0,
    }


def test_funds_pick_badge_pills_are_gated():
    text = _text(FUNDS)
    # Live-picks and Top-10 pills render the gated label, not the raw tier.
    assert text.count("badgeLabelForTier(p._trustTier, p)") >= 2
    assert "_badge.label" in text and "_badge.cls" in text
    assert "UNRATED" in text
    # Old raw-tier pill forms must not survive on pick cards.
    assert "${p._trustTier||'SANDBOX'}" not in text
    assert ">${p._trustTier}</span>" not in text


def test_picks_now_card_badge_is_gated():
    text = _text(PICKS_NOW)
    assert "const r = pickNowBadge(p);" in text
    assert "⬜ UNRATED" in text
    # The old rvol-only inline ternary must be gone.
    assert "p.rvol < 15 ? {cls:'safe-haven'" not in text
