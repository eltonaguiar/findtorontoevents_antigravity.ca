"""Regression tests for reports/render_gha_census.py.

The one thing these tests exist to prevent: the renderer's prose drifting away
from the behaviour of the tool it describes. That already happened once -- the
renderer advertised `gh api --paginate` as the enumeration method long after
`tools/gha_census_latest_run.py` had switched to explicit page walking, and the
committed report was hand-corrected while the generator still emitted the old
text. Regenerating the report silently reintroduced the wrong description.

So the assertions are about the *generated* text, not about the committed file.
A report that only stays correct until somebody re-runs the generator is not
correct.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RENDER = REPO / "reports" / "render_gha_census.py"

HEADER = [
    "id", "state", "path", "conclusion", "status",
    "created", "event", "branch", "num", "url", "detail",
]


def _write_tsv(path: Path, rows: list[dict]) -> Path:
    lines = ["\t".join(HEADER)]
    for r in rows:
        lines.append("\t".join(str(r.get(k, "")) for k in HEADER))
    path.write_text("\n".join(lines) + "\n")
    return path


def _render(tmp_path: Path, rows: list[dict]) -> str:
    tsv = _write_tsv(tmp_path / "fixture.tsv", rows)
    out = tmp_path / "out.md"
    proc = subprocess.run(
        [sys.executable, str(RENDER), "--tsv", str(tsv), "--out", str(out)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    return out.read_text()


def _row(idx: int, conclusion: str, path: str = "x.yml") -> dict:
    return {
        "id": idx,
        "state": "active",
        "path": path,
        "conclusion": conclusion,
        "status": "completed",
        "created": "2026-12-02T00:00:00Z",
        "event": "schedule",
        "branch": "main",
        "num": idx * 10,
        "url": "https://example.com/run/{}".format(idx),
        "detail": "",
    }


def test_renderer_does_not_claim_gh_api_paginate(tmp_path):
    """The provenance prose must describe the pagination the tool actually uses.

    `gh api --paginate` writes one JSON document per page back to back, which
    json.loads() rejects on page two. The renderer once advertised it anyway,
    while the actual tool walked pages explicitly. If the report ever advertises
    it again as our method, this fails before the report is regenerated and
    committed.
    """
    text = _render(tmp_path, [_row(1, "success")])

    # The old, wrong wording. If this ever comes back, the report is lying.
    assert "one paginated" not in text

    # The correct method must be described: explicit page walking.
    assert "page=N" in text, "report no longer documents explicit page walking"

    # The only permitted appearance of --paginate is the warning against it.
    for line in text.splitlines():
        if "--paginate" in line:
            assert "does not use" in line, (
                "report mentions gh api --paginate without disclaiming it: "
                + line
            )


def test_counts_are_derived_from_the_tsv(tmp_path):
    """Changed input must change the published counts.

    Guards against the report hard-coding a flattering total.
    """
    rows = [_row(1, "success"), _row(2, "success"), _row(3, "failure")]
    text = _render(tmp_path, rows)
    # 2 of 3 green = 66.7%
    assert "66.7" in text, text[:2000]


def test_output_is_ascii(tmp_path):
    """The report is committed and read in terminals; non-ASCII breaks greps."""
    text = _render(tmp_path, [_row(1, "success"), _row(2, "failure")])
    bad = [c for c in text if ord(c) > 126 or (ord(c) < 32 and c not in "\n\t")]
    assert not bad, "non-ascii chars: {!r}".format(bad[:10])


def test_missing_tsv_is_a_clean_error_not_a_traceback(tmp_path):
    """A missing census must say which tool to run, not dump a stack trace."""
    out = tmp_path / "out.md"
    proc = subprocess.run(
        [sys.executable, str(RENDER), "--tsv", str(tmp_path / "nope.tsv"),
         "--out", str(out)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr, proc.stderr
    assert "gha_census_latest_run.py" in (proc.stderr + proc.stdout)
