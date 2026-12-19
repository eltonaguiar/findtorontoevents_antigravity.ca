# 2026-12-17 — Re-block COMMODITY × multi_asset_copytrader

## What was broken
`(COMMODITY, multi_asset_copytrader)` was **not** in `BLOCKED_ASSET_STRATEGY_PAIRS`
(`audit_trail/quality_gates.py`). It had been removed on 2026-05-16 because a
reported 93.8% WR looked like a real edge. That 93.8% was later **retracted as a
pre-dedup over-emission artifact**, but the block was never restored.

Ground truth today:
- `alpha_engine/data/closed_picks.json`: all **186** COMMODITY `multi_asset_copytrader`
  picks are `CLOSED` / `FORCE_CLOSED_TOXIC` with `pnl=0`, `_wr_excluded=true`
  → **0 resolved trades**, undefined (effectively 0%) win rate.
- DB-level (`groksstuff.txt:1588`): commodity `multi_asset_copytrader`
  **n=635 WR=34.3% PF=0.74** — a losing source, not a 93.8% winner.

FUTURES `multi_asset_copytrader` was already blocked (line ~2829, WR=2.5%
escalation). COMMODITY was the remaining hole.

## What changed
One line added to `BLOCKED_ASSET_STRATEGY_PAIRS` right after the FUTURES block,
with a comment citing the ground truth and the retraction:

```python
# 2026-12-17 (opencode-financial): COMMODITY re-blocked. Ground truth in
#   closed_picks.json: all 186 COMMODITY multi_asset_copytrader picks are
#   CLOSED/force-closed toxic (pnl=0, _wr_excluded) -> 0 resolved trades.
#   DB-level: commodity multi_asset_copytrader n=635 WR=34.3% PF=0.74.
#   The 93.8% WR that once un-blocked it was retracted as a pre-dedup artifact.
("COMMODITY", "multi_asset_copytrader"),
```

File: `audit_trail/quality_gates.py` (worktree `C:\Users\zerou\_wt_label_norm`,
branch `feat/label-normalizer-readers-first`).

## How it was verified
- `python -c "import py_compile; py_compile.compile('audit_trail/quality_gates.py', doraise=True)"` → COMPILE OK.
- `ast.parse` of the module → AST OK.
- grep confirms the tuple is now in the pair list (line 2835) and the only other
  reference is the old commented-out weight entry at 5860.
- `python -m pytest tests/test_quality_gates.py -q -p no:seleniumbase` →
  **129 passed in 15.68s**.
  (The `-p no:seleniumbase` is required only because the environment's seleniumbase
  pytest plugin conflicts on `--browser` under Python 3.14; unrelated to this change.)

## Commit state
- Committed locally on `feat/label-normalizer-readers-first` as a clean +6 line diff
  (2 files: this doc + the one block line). NOT pushed: the branch has no upstream
  and carries other agents' commits, so pushing would push their work too.
- A first attempt accidentally rewrote the file's line endings (LF -> CRLF) and
  produced an 11k-line diff; it was reverted and re-applied byte-preserving LF, then
  amended. Final diff is 6 insertions in quality_gates.py.

## Sibling P0 items
- Ghost rows: dry run showed only 58 remaining (not 26,553); 58 empty-field rows
  deleted on owner approval (diag/ghost_cleanup_execute_2026-12-17.json).
- CRYPTO: no class block applied — per-strategy demotion is the correct path
  (aggregate audit3 already `reject`; valid elites + positive mean-reversion exist).
- PENNY_STOCK NO_TEST: pending owner confirmation before editing the board.
