"""Regression guard: the analyst-tracker DB must actually get staged.

Why these exist. `predictions/data/predictions.db` has never been committed to
main - `git log -- predictions/data/predictions.db` is empty. The commit step
tried, with:

    git add -f predictions/data/predictions.db predictions/data/predictions.db-journal 2>/dev/null || true

Two defects, both silent:
  1. predictions/db.py sets `PRAGMA journal_mode=WAL`, so the sidecars are
     .db-wal / .db-shm. A .db-journal never exists for this database.
  2. git aborts the ENTIRE add when any one pathspec is missing:
         $ git add -f a.db a.db-journal
         fatal: pathspec 'a.db-journal' did not match any files   (exit 128)
     Verified 2026-12-11 in a scratch repository: exit 128, nothing staged.
     `|| true` then hid the failure, so the DB was never staged and no one saw it.

These tests pin the replacement: stage the file by existence, checkpoint the WAL
first (so committing only the .db is complete), and fail loudly if staging did
not take. They read the workflow text rather than running it, so they cannot
prove the runner has the file - only that the step no longer lies about it.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "analyst-tracker.yml"


def _text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def _executable() -> str:
    """The workflow with comment lines removed.

    The fix intentionally quotes the old, broken `git add` line in a comment so
    the next reader sees what went wrong. Assertions therefore look at executable
    lines only; matching raw text would fail on that explanation.
    """
    lines = [line for line in _text().splitlines() if not line.strip().startswith("#")]
    return chr(10).join(lines)


def test_both_jobs_checkpoint_the_wal_before_staging():
    """WAL mode keeps recent pages in .db-wal; committing only .db loses them.

    Two jobs stage the DB (scrape writes it, validate refreshes stats), so both
    need the checkpoint. One without it would commit a database missing its most
    recent writes - the silent-empty-state failure this area keeps producing.
    """
    assert _executable().count("PRAGMA wal_checkpoint(TRUNCATE)") == 2, (
        "each job that stages predictions.db must checkpoint the WAL first"
    )


def test_the_journal_pathspec_is_gone():
    """The line that never staged anything, with a note that it may not return."""
    assert "predictions.db-journal" not in _executable(), (
        "db.py uses WAL, so a .db-journal never exists; naming it aborts the whole "
        "`git add` (exit 128) and nothing is staged"
    )


def test_staging_is_verified_not_assumed():
    text = _executable()
    assert "git diff --cached --name-only | grep -qx predictions/data/predictions.db" in text, (
        "a `git add` that returns 0 must still be checked against the index; that "
        "missing check is what hid this defect for months"
    )
    assert text.count("git add -f -- predictions/data/predictions.db") == 2


def test_a_missing_db_is_loud_in_the_job_that_created_it():
    """The scrape job exports JSON from the DB; no DB there is a real failure."""
    text = _executable()
    scrape = text.split("validate-prices:")[0]
    assert "::error title=analyst-db::the scraper exported JSON" in scrape, (
        "the scrape job must fail, not warn: it just read the DB to export"
    )
    assert "::error title=analyst-db::the scraper exported JSON" in text


def test_an_unchanged_db_is_not_a_failure():
    """A no-op must not fail the job; only an unstaged-and-untracked DB must.

    Now that the DB is actually committed (f61e9d37cfa, 61,440 bytes, 2026-12-11),
    `git add -f` on an unchanged file stages nothing and exits 0. The first version
    of the guard read that as "staging did not take" and failed the job: run
    48871455708 validated 10 rows, changed none, and then errored out. The same
    false positive would fail the 4-hourly scrape whenever a scrape produced no
    DB change, so the guard must tell "unchanged" apart from "never staged".
    """
    text = _executable()
    assert text.count("git cat-file -e HEAD:predictions/data/predictions.db") == 2, (
        "both staging jobs need the unchanged-since-HEAD branch"
    )
    assert "neither staged nor in HEAD" in text, (
        "the original defect (untracked DB, add staged nothing) must still fail loudly"
    )
    assert "git add returned 0 but the DB is NOT staged" not in text, (
        "that message fired on a legitimate no-op"
    )


def test_no_silent_swallow_on_the_db_add():
    text = _executable()
    for fragment in ("predictions.db-journal 2>/dev/null", "predictions.db 2>/dev/null || true"):
        assert fragment not in text, f"{fragment!r} would re-hide a failed staging"
