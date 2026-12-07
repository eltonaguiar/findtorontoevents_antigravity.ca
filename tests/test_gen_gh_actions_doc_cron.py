"""A commented-out cron must never be published as a live schedule.

Measured on main 2026-12-07: `.github/workflows/crypto-winner-scan.yml` carries
its old every-15-minutes schedule commented out beside the live every-6-hours
one:

    # Scan (was */15  */6h triggers below are sufficient)
    # - cron: '*/15 * * * *'
    - cron: '2 */6 * * *'

The generator matched `cron:` anywhere in the raw text, so the published
inventory listed `*/15 * * * *` as active. Any staleness check reading that
number then calls a healthy 6-hourly workflow "stale, expected every 15m".
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools._gen_gh_actions_doc import CRON_RE, build_document, parse, strip_comments

WORKFLOW = """\
name: Crypto Winner Scanner  Auto Scan

on:
  schedule:
    # Scan (was */15  */6h triggers below are sufficient)
    # - cron: '*/15 * * * *'
    - cron: '2 */6 * * *'
    # Weekly  self-learning
    - cron: '2 3 * * 0'
  workflow_dispatch:

jobs:
  scan-and-track:
    runs-on: ubuntu-latest
"""


def _write(tmp_path: Path, text: str = WORKFLOW) -> Path:
    p = tmp_path / "crypto-winner-scan.yml"
    p.write_text(text, encoding="utf-8")
    return p


def test_commented_cron_is_not_reported(tmp_path):
    info = parse(_write(tmp_path))
    assert info["cron"] == ["2 */6 * * *", "2 3 * * 0"]
    assert "*/15 * * * *" not in info["cron"]


def test_raw_text_regex_would_have_matched_the_disabled_schedule(tmp_path):
    """Pins the defect itself, so the fix cannot be reverted silently."""
    raw = _write(tmp_path).read_text(encoding="utf-8")
    assert "*/15 * * * *" in CRON_RE.findall(raw)
    assert "*/15 * * * *" not in CRON_RE.findall(strip_comments(raw))


def test_strip_comments_keeps_live_values_and_drops_trailing_comments():
    text = "  - cron: '0 * * * *'   # hourly\n#  - cron: '1 * * * *'\n"
    assert strip_comments(text).strip() == "- cron: '0 * * * *'"


def test_all_live_crons_are_kept(tmp_path):
    info = parse(_write(tmp_path))
    # A fix that simply dropped every commented line must not also drop real ones.
    assert len(info["cron"]) == 2


def test_generated_document_does_not_show_the_disabled_schedule(tmp_path):
    doc = build_document([parse(_write(tmp_path))], "2026-12-07")
    assert "`2 */6 * * *`" in doc
    assert "`*/15 * * * *`" not in doc


def test_parse_survives_a_workflow_with_no_schedule(tmp_path):
    p = tmp_path / "manual.yml"
    p.write_text("name: Manual\non: workflow_dispatch:\njobs:\n  go:\n    runs-on: ubuntu-latest\n",
                 encoding="utf-8")
    assert parse(p)["cron"] == []
