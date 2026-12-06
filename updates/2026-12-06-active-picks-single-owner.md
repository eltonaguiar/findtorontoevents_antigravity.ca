# `active_picks.json` single owner + pick-data integrity sweep (2026-12-06)

Issue: [#1389](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389)

## What was broken

### 1. `alpha_engine/data/active_picks.json` had no owner

Twelve producers wrote the file and every one did a **whole-file replace**:

`production_scanner` → `forward_validator.save_active_picks`, `copy_trader_intel/main.py`,
`.github/workflows/copy-trader-intelligence.yml` Step 3, `academic-strategies-daily.yml`,
`momentum-catcher.yml`, `ml-strategy-reviver.yml`, `winner-pattern-scanner.yml`,
`volatile-alt-scanner.yml`, `prediction-market-agents.yml`, `inject_quan.py`,
`forex_smart_picks.py`, `top3_consensus_runner.py`.

Whichever job finished last decided the contents. Evidence from two consecutive
copy-trader runs on 2026-12-06:

| time (UTC) | run | rows |
|---|---|---|
| 02:56:44 | `635d89feaa28` (whole-file rewrite) | copy-trader rows wiped |
| 02:58:06 | `492121373075` (ALPHA ENGINE rewrite) | rewritten from scratch |
| 03:33 | #1511 merged (freshness stamping) | — |
| 04:16 | `47605579234` Step 3 merge | 75 |

Rows were never *closed*; they were *overwritten*.

### 2. The copy-trader merge deleted 125 of 163 picks in one pass

`copy_trader_intel/main.py` deduplicated the merged book on `symbol` alone.
From run `47605579234`:

```
[MERGE-CONFLICT] Resolved 61 LONG/SHORT conflicts after merge
[MERGE] 163 copy trader picks merged into alpha engine (38 total)
```

163 picks in, 38 out. Every distinct strategy on a symbol was collapsed into a
single row. A deleted pick never resolves, so the deleted strategy silently
loses its forward-testing observation — it is not just data loss, it is a hole
in the forward record that makes the strategy look untested rather than wrong.

### 3. Fabricated profit factor on zero-trade wallets

`copy_trader_intel/hyperliquid_scraper.py`:

```python
profit_factor = gross_profit / gross_loss if gross_loss > 0 else 99.99
```

The `else` branch covers "no closed trades", which is **undefined**, not
"infinitely good". A wallet with zero trades therefore scored the full PF bonus
(`>= 3.0` → `+25` edge) and printed `PF:100.0`. Observed the same run:

```
Analyzing whale_440M_acct...  WR:0% PnL:$0 PF:100.0 Trades:0 FLAT Edge:0
Analyzing whale_94M_monthly... WR:0% PnL:$0 PF:100.0 Trades:0 FLAT Edge:0
```

`performance_tracker.py` had the same shape (`99.0 if gross_win > 0 else 0.0`),
which is where the `+0.0%` / censored-PF trader rows came from.

### 4. Unmeasurable closes were recorded as `pnl_pct = 0.0`

Both stale closers stamped a **breakeven return** on trades whose price was
never observed:

* `alpha_engine/force_close_breached.py` — `exit_price = entry`, `pnl_pct = 0.0`
* `alpha_engine/production_scanner.py` — `pnl_pct = 0.0`, `pnl_dollar = 0.0`

The repo already has the opposite contract, enforced in
`tests/test_resolver_pnl_null.py` for `tools/resolve_stale_open_picks.py`:
*unmeasurable closes persist `pnl_pct = NULL`, never `0.0`*. These two paths
did not follow it. The 2026-12-06 sweep found 6 rows (0.29% of 2238 resolved)
carrying `pnl_pct = 0.0` with `exit_reason` `STALE_NO_DATA` (3, `exit_price`
`None`) and `BLACKLISTED` (3, closed at entry).

### 5. `wallet_strategy_profiler` read a nine-month-old roster

`load_hyperliquid_traders()` read only `hyperliquid_trader_database.json`,
generated **2026-03-21** (259 days stale), while
`hyperliquid_scraper.run_full_scan` rewrites `trader_profiles.json` **hourly**
(186 profiles at the time of this fix). The profiler saw 27 quality traders from
a dead roster instead of 45 from the live one.

## What changed

### `alpha_engine/active_picks_store.py` (new)

A single write primitive with an explicit ownership contract:

1. **Every writer declares an owner.** Rows carry `_owner`. A writer may only add
   or replace rows it owns; other owners' rows are preserved.
2. **One lock** — `flock` on `<file>.lock`, so two jobs cannot interleave
   read-modify-write.
3. **One cap policy** — `MAX_PER_SYMBOL` / `MAX_PICKS` are applied once by the
   store and only to the calling owner's rows.
4. **Expiry, not erasure** — preserved foreign rows are dropped only when
   `prune_active_picks.is_expired()` says they are past their hold window, and
   they are archived first.
5. **Atomic replace** — temp file + `os.replace`, with a `.bak` of the previous
   contents.

Legacy rows have no `_owner`; they are attributed from `source_system` /
`strategy` prefixes, and anything unattributed is `alpha_engine`'s.

CLI: `python -m alpha_engine.active_picks_store {merge,audit}`.

### Adopted in

* `alpha_engine/forward_validator.py::save_active_picks` — splits foreign rows
  out before applying caps, then writes through the store.
* `copy_trader_intel/main.py` — no longer strips other producers' rows; dedupes
  on identity `(source_system, strategy, symbol, direction, entry)` instead of
  `symbol`; direction conflicts are **counted, not deleted**.
* `.github/workflows/copy-trader-intelligence.yml` Step 3 — inline whole-file
  replace replaced by
  `python -m alpha_engine.active_picks_store merge --from ... --owner copy_trader_intel`.

### Outlier fixes

* `hyperliquid_scraper.py` — `profit_factor = None` with zero closed trades (no
  PF edge points, prints `n/a`); `[DEAD]` status; `qualified` requires
  `total_closed > 0`.
* `performance_tracker.py` — `profit_factor_censored` flag plus
  `decided_trades`, so `99.0` is never presented as a measurement and
  `0.0% / 0 wins` on zero resolved trades is identifiable as absence of data.
* `force_close_breached.py` + `production_scanner.py` — `STALE_NO_DATA` closes
  persist `pnl_pct = None`, `pnl_dollar = None`, `excluded_from_stats = True`,
  matching the existing null-PnL contract.
* `wallet_strategy_profiler.py` — roster prefers the hourly live scan, falls
  back to the static DB, deduplicated by address: **45 quality / 199** traders
  (up from 27 from the stale roster).

### `tools/data_quality_sweep.py` (new)

Reports, with exit code 2 on critical / 1 on warning:

* duplicate identities in `active_picks.json`
* expired rows still in the active book
* resolved `closed_picks` rows with `pnl_pct == 0.0` (broken down by
  `exit_reason` and source)
* resolved rows with no PnL, and extreme PnL outliers
* censored profit factor and zero-sample performance rows
* stale / empty critical sources
* Hyperliquid roster age and dormant wallets

## How it was verified

* `python3 tests/test_active_picks_store.py` — **23 tests pass**, including
  `test_two_strategies_on_one_symbol_are_distinct` (the 163→38 regression) and
  `test_caps_do_not_delete_foreign_rows`.
* Dry-run of an `alpha_engine` save over the real 75-row book on `main`:

  ```
  alpha_engine owns 1 of 75
  foreign_preserved: 74, total_rows: 75, written: 0
  ```

  Before this change the same save replaced all 75 rows.
* `merge_write(owner="copy_trader_intel", ...)` on the real CT file collapses the
  9 duplicate clone identities the sweep found, without touching other owners.
* `python3 tools/data_quality_sweep.py` on `origin/main` data:
  before/after findings are recorded below.
* All touched files pass `py_compile`; the workflow YAML parses.

### Sweep result (2026-12-06)

Real, still open after this change:

| finding | status |
|---|---|
| 9 duplicate clone identities in `active_picks.json` | fixed by the identity dedupe on the next CT run |
| `copy_trader_intel/data/bingx_picks.json` is 2 bytes | **open** — dead source since 2026-05-23 (`34463f11ab70`) |
| `hyperliquid_trader_database.json` 259 days old | mitigated — profiler now prefers the live roster; file itself is a static snapshot |
| 6 resolved rows with `pnl_pct = 0.0` | historical rows; new `STALE_NO_DATA` closes now persist `None` |

A false positive from the first version of the sweep is retracted in the fix:
it read `total_trades` on the Hyperliquid database and reported "89 dormant
wallets (100%)". The field is `closed_trades_with_pnl`; 73/89 carry trades. The
check now reads the right field and reports 16/89 dormant (18%).

## Known limitations

* `forward_validator.py` imports `pandas`, which is not installed in the local
  worktree, so it was verified by `py_compile` and by the store tests rather
  than a local import. CI has `pandas`; the `ci-tests` job exercises it.
* The single-owner contract covers `alpha_engine/data/active_picks.json` only.
  The per-system books (`copy_trader_intel/data/active_picks.json`, etc.) still
  use whole-file writes by design — they have one writer each.
* `bingx_picks.json` being empty is left as a visible critical finding rather
  than silenced.
