# audit-dashboard pp_price UnboundLocalError fix

**Date:** 2026-12-09
**Branch (worktree):** `fix/audit-dashboard-pp-price-20261209` (isolated worktree off `main` @ d3638ae469843)
**Found by:** swarm — fail-remediation (board #150), longjobs-a (board #203), logs-b (board #73)

## What was broken

`audit-dashboard.yml` failed 27.27% of 76 runs. The dominant cause is not MySQL auth — it is a reproducible **code defect** in `audit_trail/universal_pick_resolver.py`:

```
UnboundLocalError: cannot access local variable 'pp_price' where it is not associated with a value
   at audit_trail/universal_pick_resolver.py:1980 ("current_price_at_resolve": pp_price)
```

**Root cause.** In the resolve loop:
- Line 1933-1938: when `intrabar_bars` exist and `_check_tp_sl_intrabar()` returns a hit, `result` is set and `_res_method = "intrabar"`.
- `pp_price` was only ever assigned inside the `close_approx` fallback block (line 1950, `_per_pick_price(...)`), which runs only `if result is None and not pick.get("_intrabar_no_postentry_bars")`.
- So when a pick resolved via the **intrabar-first-touch** path, `result` was truthy but `pp_price` was never bound, and the `resolved` dict at line ~1970 referenced the unbound name → crash.
- Trigger amplifier: Binance returns **HTTP 451 (geo-block)** for ~every symbol on the runner IP; `_fetch_prices_failover()` / `_fetch_binance_klines_ohlcv()` log warnings and continue, so the intrabar path is the one commonly taken.

Because the "Resolve active picks" step is `continue-on-error: false` (fail-hard since 2026-05-20), the crash reds the whole job and skips all 40+ downstream steps.

## What I changed

`audit_trail/universal_pick_resolver.py`, inside the per-pick resolve loop, before the `if intrabar_bars:` branch:

```python
pp_price = current_price   # init before `if result:` block (fix)
if intrabar_bars:
    result = _check_tp_sl_intrabar(pick, intrabar_bars)
```

`pp_price` is now always bound. The `close_approx` fallback still overrides it with the pick's own per-pick price (`_per_pick_price(...)`) when that path runs, so the close-approx accuracy semantics are unchanged.

## Verification

- `python3 -m py_compile audit_trail/universal_pick_resolver.py` → OK (SYNTAX OK / COMPILE OK).
- Diff confined to the one init line + explanatory comment (see `git diff`).

## Recommended follow-ups (not done here)

1. Add `data-api.binance.vision` as a 5th fallback host in `_fetch_binance_klines_ohlcv()` (the price fetcher already lists it; the klines fetcher does not) to reduce HTTP 451 geo-blocks. (fail-remediation #150)
2. Re-dispatch `audit-dashboard.yml` on `main` after this merges to confirm green.
3. Add a unit test that resolves a pick via the intrabar-first-touch path to lock the regression (pp_price bound).

## Related
- Run evidence: 48091576125 (12-08 15:16) and 47819508641 (12-07 12:23), both failed at the "Resolve active picks" step with the same UnboundLocalError.
- The 3h cron (`10 */3 * * *`, since 2026-11-16) already fixed the prior 43% scheduled-fire loss (board #15); this fix addresses the remaining code crash.
