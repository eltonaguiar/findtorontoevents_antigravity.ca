# Resolver: terminal stamps were computed and thrown away

**Date:** 2026-12-01
**Files:** `alpha_engine/outcome_resolver.py`, `tests/test_outcome_resolver_terminal_persist.py`
**Workflow:** `outcome-resolver.yml` (hourly)

## What was broken

The hourly resolver reported the *same* queue every run:

```
Unresolved found:      30
Successfully resolved: 0
No price available:    1
```

and the run log (`alpha_engine/data/outcome_resolver_log.json`) recorded
`blacklisted_skipped: 29` at both 10:26 and 10:52 — i.e. the blacklist pass ran,
tagged the picks, and then nothing changed. `git log` on `main` shows three
consecutive commits from the job: `auto: outcome resolver - resolved 0 picks (WR=0%)`.

Two independent defects kept the queue non-empty forever:

### 1. The save was gated on `resolved`

```python
# main(), step 5
if not dry_run and resolved:
    ...rewrite closed_picks.json...
```

`resolve_single_pick` stamps a blacklisted strategy with
`exit_reason=BLACKLISTED` + `_resolve_terminal=True` **in place** and the loop
then `continue`s without appending it to `resolved`. So on a run where every
unresolved pick is a blacklist skip, `resolved == []` and the file is never
written — the stamps die with the process. The next hour re-reads the untagged
rows, re-finds 30, re-stamps 29, and saves nothing. Confirmed against the
committed data: `main`'s `alpha_engine/data/closed_picks.json` still held 29
rows with `exit_reason=FORCE_CLOSED_TOXIC` and `exit_price == entry_price`.

Reproduced exactly from `origin/main` data: 502 core + 1729 rapid_fire rows →
30 unresolved = 29 `futures_momentum` (SI=F 10, PL=F 10, HG=F 7, ZS=F 2) plus
1 `luxalgo_confluence` LINKUSDT.

### 2. The implausible-PnL path was not terminal either

`resolve_single_pick` caps PnL by asset class and, when the stored price pair
exceeds the cap, sets `_pnl_implausible` and returns **without** a terminal
stamp (deliberately, to avoid writing a corrupt PnL). That pick then looks
exactly like a pending one: `exit_price == entry_price`, `pnl_pct == 0.0`. It
retries hourly and can never succeed, because entry/exit are corrupt by more
than the cap. The LINKUSDT row is the live example — id says `ADAUSDT`,
symbol says `LINKUSDT`, entry 0.1502 vs spot 9.32 → −6100%.

## What changed

1. `_should_persist(resolved, terminal_skipped, dry_run)` — a run rewrites
   `closed_picks.json` when **anything** left the queue, resolved or terminal.
   The step-5 gate now calls it.
2. `is_unresolved()` returns `False` for any pick carrying `_resolve_terminal`,
   so a persisted terminal stamp is honoured on the next read. (Previously only
   the `exit_reason == "BLACKLISTED"` string was special-cased.)
3. The implausible-PnL branch now stamps `_resolve_terminal=True` and
   `_resolve_terminal_reason="PNL_IMPLAUSIBLE"`, and sets
   `exit_reason="QUARANTINED_IMPLAUSIBLE_PNL"` when the field is blank. The PnL
   stays 0.0, so the row still contributes nothing to win-rate aggregates; it
   simply stops being retried.
4. `_bl` (the report's `blacklisted_skipped`) now counts only picks that were in
   *this run's* unresolved set, not every pick ever stamped terminal — otherwise
   the number would inflate on every subsequent run and
   `no_price_available = unresolved_before - resolved - _bl` would go negative.

## Verification

- `tests/test_outcome_resolver_terminal_persist.py` (7 cases): `_should_persist`
  matrix, `is_unresolved` honours `_resolve_terminal`, implausible PnL is
  quarantined once and not re-queued, blacklisted strategy leaves the queue.
- Existing resolver suites unchanged: `test_outcome_resolver_v21_bugfixes.py`,
  `test_outcome_resolver_noncrypto.py`, `test_intrabar_resolver.py`,
  `test_outcome_resolver_slippage_wire.py` → 39 passed, 2 skipped (the 2 skips
  are the pre-existing FOREX hold-window regression documented in that file).
- Replayed `main`'s committed data offline: 30 unresolved → 29 stamped terminal,
  `_should_persist` True, 1 left (LINKUSDT, quarantined as soon as a spot price
  is fetched — the CI run at 10:52 did fetch 9.32 and logged `PNL_IMPLAUSIBLE`).

## What this does not fix

The 29 `futures_momentum` picks keep `exit_reason=BLACKLISTED` and `pnl_pct=0`,
so they are closed without an outcome — by design, since the strategy is
blocked (M-110) and its PnLs would pollute per-strategy aggregates. If they
should carry a real outcome instead, the strategy has to come off the blocklist
first; that is a separate decision, not a resolver bug.
