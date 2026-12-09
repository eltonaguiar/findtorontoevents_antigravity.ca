# 2026-12-09 — PR #1649 (symbol normaliser) rebuilt on main

## What was broken

PR **#1649** (`fix/symbol-hygiene`, "one verified normaliser for the whole
yfinance-404 class") had drifted ~2200 commits behind `main` and reported
**14 pass / 2 fail, CONFLICTING**. The PR head even carried two stale merge
commits (`5abeb3bb`, `72856f17`) that pulled an old main snapshot in.

A plain hand-merge of the branch against `main` conflicts on **217 data
files** (`*_picks.json`, ledgers, dashboards) that main's hourly automations
rewrite continuously — those conflicts are noise, not signal, and merging them
by hand risks clobbering fresh automation output.

Strategy per the assignment: **do not** hand-merge the branch. Rebuild the
change **on top of current main** instead.

## What was done

1. Created an isolated worktree from the live `origin/main` tip
   (`16e7b69be98a7`) — the shared checkout is being written to by background
   automation, so the rebuild is done in its own clean tree.
   Branch: `rebuild-pr-1649-symbols`, worktree `/home/eaguiar2015/wt-pr1649`.
2. Cherry-picked the **single substantive PR commit** `18b19a968a53c`
   ("fix(symbols): one verified normaliser …") onto that main.
3. Resolved the **7 source-file conflicts** (no data files — the whole point of
   the rebuild). In every case the conflict is the same story: main already grew
   an ad-hoc, per-module copy of the symbol fix after the PR was written, and
   the PR replaces that copy with the shared normaliser. Resolution = keep the
   PR's shared-normaliser side.

   | File | Resolution |
   |---|---|
   | `KIMI_RISEOFTHECLAW/backtest_engine.py` | use `normalize_symbol(sym)`; drop the local `_YF_ALIAS`/`_YF_DEAD` tables (already pre-filtered above) |
   | `KIMI_RISEOFTHECLAW/multi_source_fetcher.py` | keep the new `_hygiene()`; drop the now-redundant module-level `_YF_TICKER_ALIAS`/`_DEAD_YF_TICKERS` tables |
   | `shared/multi_source_fetcher.py` | keep the new `_normalize_symbol` import; drop `_YF_TICKER_REMAP`/`_YF_UNSUPPORTED` |
   | `STOCKS/scanners/delisted_symbols.py` | keep the thin re-export of `shared.symbol_hygiene` (single source of truth) |
   | `alpha_engine/active_picks_sync.py` | keep the hygiene-driven `ticker_map`; drop `_YF_SPOT_METAL_ALIAS` |
   | `copy_trader_intel/multi_asset_copytrader_scraper.py` | keep the alias `DAX -> ^GDAXI` comment fix (same mapping on both sides) |
   | `forward_trade_executor_v2.py` | keep the `_symbol_to_yf` that delegates to the normaliser; drop the old local `-USD` appender |

4. Verified no dangling identifiers remain from the dropped tables
   (`_DEAD_YF_TICKERS`, `_YF_TICKER_ALIAS`, `_YF_TICKER_REMAP`, `_YF_UNSUPPORTED`,
   `_YF_DEAD`, `_YF_ALIAS` → none).

## Verification (local)

- Diff vs `origin/main` is **22 files, all `.py`/`.json`, 900 insert / 240
  delete** — no data-file churn.
- `python -m py_compile` clean on all 20 touched modules.
- `ruff check` clean on every touched `.py`.
- `pytest tests/test_symbol_hygiene.py tests/test_delisted_symbols.py` →
  **44 passed**.
- Wider sweep of every test module that references a changed module (failover,
  active-picks-sync, portfolio-kills, row-identity, deploy mask, …) →
  **185 passed, 0 failed**.
- Live normaliser behaviour through the real code path:
  `XAUUSD→GC=F`, `SQ→XYZ`, `FDAX→^GDAXI`, `ZW=F-USD→ZW=F`, `SNDL-USD→SNDL`,
  `POPCAT1-USD→None`, `NKLA→None`, `MULN→None`.

## Note on branch history

An earlier rebuild attempt exists as `fix/symbol-hygiene-rebuild`
(`9efedee4` + `8ccd5ee3`, CI run 48347976653 → success). That branch has since
been deleted/orphaned on the remote (`git ls-remote` shows no such ref).
`rebuild-pr-1649-symbols` is the rebuild landed from this worktree; its diff vs
main is the symbol-hygiene change only.

## Next step

Push `rebuild-pr-1649-symbols`, open it against `main` (or retarget #1649 to
this head) so the full **CI Tests** suite runs, then merge once green.
