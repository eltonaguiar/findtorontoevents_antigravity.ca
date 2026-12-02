# 2026-12-02 — close four GitHub Actions silent failures

Source: `reports/GHA_AUDIT_2026-12-02.md` (410 logs read across 413 workflows). Each item below was a
**job that reported success while doing nothing**, which is why none of them showed up as red.

## 1. Kelly position sizing never ran

`alpha_engine/production_scanner.py` (section 6h) does `from kelly_position_sizer import
apply_kelly_sizing`, but `kelly_position_sizer.py` never defined that name. The import raised
`ImportError`, the surrounding `except` printed `[KELLY] Position sizing skipped (non-fatal):
cannot import name 'apply_kelly_sizing' from 'kelly_position_sizer'`, and the scan continued.

**Change:** added `apply_kelly_sizing(picks, portfolio_value, fraction)` — a thin, non-raising
wrapper over the existing `compute_position_size()`, skipping picks that already carry
`kelly_size_usd`.

**Verified:** `apply_kelly_sizing` on two picks returns USD sizes (BTCUSDT 416.67, AAPL 394.57 at a
10k bankroll) and mutates in place. The exact import that used to raise now succeeds.

## 2. `elite_scorer` unimportable in the Live Scanner

`alpha-engine-live.yml` ran `python -c "from elite_scorer import ..."` with
`PYTHONPATH=${{ github.workspace }}`, but the module lives at `alpha_engine/elite_scorer.py`.
Every run logged `ModuleNotFoundError: No module named 'elite_scorer'` and fell through to the
step's `|| echo "Elite scorer failed (non-fatal)"` guard, so picks were never scored.

**Change:** `PYTHONPATH: ${{ github.workspace }}:${{ github.workspace }}/alpha_engine`.

**Verified:** the old PYTHONPATH reproduces `ModuleNotFoundError`; the new one imports
`enrich_picks_with_elite_score` successfully.

## 3. Audit-DB sync silently skipped

`alpha_engine/audit_sync.py` resolves `MYSQL_*` then `DB_*` then `AUDIT_DB_*`. Neither
`alpha-engine-fast.yml` nor the Live Scanner's cycle step exported any of them, so every run printed
`[AUDIT SYNC] MySQL credentials not found in env -- skipping MySQL sync` — ALPHA FAST 21 times,
Live Scanner 20 times in the sampled logs — and the audit DB stopped receiving trade-log rows.

**Change:** both steps now export `AUDIT_DB_HOST=mysql.50webs.com`,
`AUDIT_DB_USER=ejaguiar1_stocks`, `AUDIT_DB_PASS=${{ secrets.MYSQL_PASSWORD }}`,
`AUDIT_DB_NAME=ejaguiar1_stocks`, mirroring the mapping already used by `audit-dashboard.yml`
(which documents why `MYSQL_*` must NOT be exported: stale values shadow the correct ones and
produce `1045 Access denied`).

**Verified:** both workflow files still parse; the four variables appear on the scanner steps.
End-to-end confirmation requires a scheduled run with repo secrets.

## 4. DSR gate skipped — verdict change NOT shipped (reverted)

**What looked wrong:** a DSR gate that returns ``ok=None, skipped=True`` (no
``NB_TRIALS_BY_CLASS`` baseline, or too few returns) is not a pass, yet
``_verdict()`` accepted ``spa_ok`` in its place, so a class could reach
MONEY_READY with zero multiple-testing correction applied.

**First attempt:** cap the verdict below MONEY_READY whenever ``dsr.ok is None``.
**Reverted:** ``tests/test_dsr_baseline_skip.py`` pins the opposite — "``_verdict``
cannot promote on a *skipped DSR alone* (SPA may still carry the class, because
SPA is family-wise)". That is a documented, deliberate design: a skipped DSR is
not evidence of edge, and SPA is the family-wise gate that can still carry a
class. My cap broke that contract (``CI Tests`` failed with
``assert 'WATCH' == 'MONEY_READY'``), so the hunk was dropped entirely.

**What is actually enforced today:** a skipped DSR cannot promote a class by
itself (``spa_ok=False`` → not MONEY_READY), and a class with no baseline still
publishes no ``dsr_score``. That is the correct behaviour and it is already
tested. Nothing was suppressed to make a gate green.

## 5. CI Tests — FTP test double missing `size()`

`tests/test_movies_rating_refresh.py` doubles `ftplib.FTP_TLS` for the deploy step. Commit
4fdb274 (`size-verify FTP uploads on 50webs hosts`, 2026-12-02 09:28Z) added `ftp.size()` to
`deploy-movieshows-all.yml` without updating the double, so every push to main failed CI with
`AttributeError: 'FTP' object has no attribute 'size'`: 2 failed / 8,520 passed.

**Change:** the double now implements `mkd()`, `storbinary()` recording the uploaded byte count, and
`size()` returning that count for the remote path — i.e. it mirrors the real post-upload oracle
instead of faking a constant.

**Verified:** `pytest tests/test_movies_rating_refresh.py` → 17 passed.

## 6. Competition deploy — FTP 530 on every attempt

`Deploy Competition to Live Site` failed **55 times in 21 days**; the log shows
`cd: Login failed: 530 Login authentication failed` on the first `lftp` command, i.e. the credentials
never authenticated.

The 50webs user/pass pair (`FTP_USERNAME_50WEBS` / `FTP_PASSWORD_50WEBS`) is the same pair
`audit-dashboard.yml` uses successfully, but that job connects with `secrets.FTP_HOST` while
`deploy-competition-to-site.yml` used `secrets.FTP_SERVER`.

**Change:** `FTP_SERVER: ${{ secrets.FTP_HOST || secrets.FTP_SERVER }}` (fallback keeps the old
behaviour if `FTP_HOST` is unset) plus one diagnostic line that prints whether host/user/pass are
set — never their values.

**Verified:** both workflow blocks parse; `bash -n` on each extracted `run:` block returns 0. The
530 itself can only be confirmed cleared by a real run — if it persists, the secret needs rotating,
which no workflow change can do.
