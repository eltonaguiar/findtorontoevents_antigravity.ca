"""The verdict rule of the live fold probe, driven through the real PHP function.

Why this exists
---------------
``scripts/sync/db_diag_fold_probe.php`` answers Home-66 by writing three different
bodies for one synthetic ``(table_name, row_key, origin_site)`` and reporting what
``sync_changelog`` did. That measurement is only evidence if the rule turning it
into "folded" or "appending" is right -- and a wrong rule fails exactly the same
way a broken fold does: silently, with a plausible-looking JSON body.

``fold_probe_verdict.php`` holds that rule with no database, no host and no HTTP,
so it can be evaluated here. The interesting failure is not "3 rows read as 3 rows";
it is a fold that bumps ``sync_version`` while leaving an OLD body queued (the
destination would apply a stale list) or one that keeps the original
``changed_at`` (the write's age vanishes from the queue).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
VERDICT = REPO_ROOT / "scripts" / "sync" / "fold_probe_verdict.php"
PHP = os.environ.get("PHP_BINARY") or shutil.which("php")

DRIVER = r"""<?php
require_once __VERDICT__;
$args = json_decode($argv[1], true);
echo json_encode(fold_probe_verdict($args['saves'], $args['final']));
"""


def _verdict(saves, final):
    assert PHP, "PHP CLI is required; set PHP_BINARY if it is not on PATH"
    with tempfile.TemporaryDirectory() as tmp:
        driver = Path(tmp) / "verdict_driver.php"
        driver.write_text(DRIVER.replace("__VERDICT__", "'" + str(VERDICT).replace("'", "\\'") + "'"),
                          encoding="utf-8")
        proc = subprocess.run(
            [PHP, str(driver), json.dumps({"saves": saves, "final": final})],
            capture_output=True, text=True, timeout=60,
        )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def _save(rev, rows_before, rows_after, ids, sv, changed_at, queued_rev):
    return {
        "revision": rev,
        "rows_before": rows_before,
        "rows_after": rows_after,
        "ids_after": ids,
        "changelog_sync_version_after": sv,
        "changed_at_after": changed_at,
        "queued_body_rev_after": queued_rev,
    }


def _folded_saves():
    return [
        _save(1, 0, 1, [41], [1], ["2026-12-24 20:00:01"], 1),
        _save(2, 1, 1, [41], [2], ["2026-12-24 20:00:02"], 2),
        _save(3, 1, 1, [41], [3], ["2026-12-24 20:00:03"], 3),
    ]


def _one_row(sv=3, changed_at="2026-12-24 20:00:03", body_bytes=175000):
    return {
        "rows": 1,
        "ids": [41],
        "changelog_sv": [sv],
        "changed_at": [changed_at],
        "body_bytes": [body_bytes],
    }


def test_a_fold_is_recognised():
    v = _verdict(_folded_saves(), _one_row())
    assert v["fold_ok"] is True
    assert v["rows_after_three_saves"] == 1
    assert v["distinct_ids"] == 1
    assert v["changed_at_advanced"] is True
    assert v["body_matches_latest_revision"] is True


def test_three_appended_rows_are_not_a_fold():
    """The defect Home-66 describes: one 175 KB body per save, three rows."""
    final = {
        "rows": 3,
        "ids": [41, 42, 43],
        "changelog_sv": [1, 2, 3],
        "changed_at": ["2026-12-24 20:00:01", "2026-12-24 20:00:02", "2026-12-24 20:00:03"],
        "body_bytes": [175000, 175000, 175000],
    }
    v = _verdict(_folded_saves(), final)
    assert v["fold_ok"] is False
    assert v["rows_after_three_saves"] == 3
    assert "3" in v["reason"] and "1" in v["reason"]


def test_two_rows_is_a_partial_fold_and_still_fails():
    final = {
        "rows": 2,
        "ids": [41, 42],
        "changelog_sv": [2, 3],
        "changed_at": ["2026-12-24 20:00:02", "2026-12-24 20:00:03"],
        "body_bytes": [175000, 175000],
    }
    assert _verdict(_folded_saves(), final)["fold_ok"] is False


def test_a_fold_that_queues_a_stale_body_fails():
    """Same row, newest version, but rev1's body: the destination would apply an old list."""
    saves = _folded_saves()
    saves[2]["queued_body_rev_after"] = 1
    v = _verdict(saves, _one_row())
    assert v["fold_ok"] is True          # the row count and version are right ...
    assert v["body_matches_latest_revision"] is False  # ... but the content is not
    assert "rev1" in v["reason"]


def test_a_fold_that_keeps_the_original_changed_at_fails():
    saves = _folded_saves()
    saves[2]["changed_at_after"] = ["2026-12-24 20:00:01"]
    v = _verdict(saves, _one_row())
    assert v["changed_at_advanced"] is False
    assert v["reason"] == "the folded row kept its original changed_at"


def test_a_row_with_the_wrong_surviving_version_is_not_a_fold():
    """Folding v1 over v3 would let apply skip the queued write entirely."""
    v = _verdict(_folded_saves(), _one_row(sv=2))
    assert v["fold_ok"] is False
    assert "sync_version 2" in v["reason"]


def test_an_incomplete_run_cannot_claim_a_fold():
    v = _verdict(_folded_saves()[:2], _one_row())
    assert v["fold_ok"] is False
    assert v["saves"] == 2
    assert v["reason"] == "probe did not complete three saves"
