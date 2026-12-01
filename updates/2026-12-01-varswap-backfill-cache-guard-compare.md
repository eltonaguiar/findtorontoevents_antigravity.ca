# Ledger backfill, price-cache guard, and structure comparison

Date: 2026-12-01 · Agent: `freebuff-deepseek-v4-1-flash-fast` · Status: verified, local commit only

Three follow-ups on the variance-risk-premium work. The headline is in §3: the put spread's apparent
superiority over the variance swap is a pricing artefact, and it disappears when the credit is measured
instead of modelled.

## 1. What was broken: `fetch()` returned stale prices silently

`tools/research/vrp_forward.fetch` is the shared price loader for every VRP/var-swap script. It read
whatever CSV happened to be in `data/cache/vol/` and returned it with **no date check at all**. The
failure this sets up is not hypothetical: the two ledger rows settle 2026-12-31, and a settlement run on
that date against a cache that had stopped updating in November would compute a December payoff from
November prices and print a plausible, wrong number with no error anywhere.

**Changed** (`tools/research/vrp_forward.py`):

- `MAX_STALE_BDAYS = 3` — a cache may lag three business days (weekend plus one holiday) before it is
  called stale.
- `business_days_stale(last, asof)` — whole business days between the last close and the as-of date.
- `_check_freshness(...)` runs on **both** the cache-hit and the fresh-download path, so a Yahoo response
  that itself lags is caught too.
- Default behaviour is a `StaleCacheWarning`; `fetch(..., strict=True)` raises `StaleCacheError`.
  `asof=` lets a caller assert against a future settlement date.
- Default is a warning, not an exception, because making it fatal would have broken every existing
  caller on the first holiday weekend. Scripts that settle money should pass `strict=True`.

**Verified:** last close 2026-11-30 → `business_days_stale` is 1 at 2026-12-01 (no warning), 4 at
2026-12-04, 23 at 2026-12-31. `fetch("^GSPC", asof=2026-12-31)` emits `StaleCacheWarning`;
`strict=True` raises with the exact message. Normal use (`^GSPC`, `SPY`, `^VIX`) emits **0** warnings,
so nothing already working is now noisy.

## 2. What was missing: neither ledger had a single settled row

Both ledgers held exactly one line — the live 2026-11-30 ticket, `status: pending`. A ledger with no
resolved rows cannot be used to judge anything.

**Added** `tools/research/varswap_ledger_backfill.py`: writes every month the sealed engine has already
carried to its expiry close — **238 months per ledger, 2007-01-31 → 2026-10-30** (156 in-sample, 82
out-of-sample).

Every backfilled row carries `"source": "backfill"`, `"prospective": false` and `"regime"`. Those tags
are load-bearing: these are the same months the strategy was selected on, so they are **context, never
forward evidence**. The live ticket keeps `"prospective": true`.

**Verified:**

- The two pending lines are byte-identical before and after — md5 `116800a27efa40665c4c8556da93b425`
  (`var_swap_ledger.jsonl`) and `5aaea67fcd14d31cad9149cd0650c526` (`vrp_forward_ledger.jsonl`). The
  backfill preserves them verbatim rather than re-serialising them.
- Idempotent: re-running replaces the backfilled rows and leaves prospective lines untouched.
- `varswap_ledger_resolve.py` no longer prints 238 lines per ledger; it summarises them as one
  `resolved_backlog` entry with `n: 238` and still reports the live row as `pending 0/21`.

## 3. Structure comparison — the put spread's edge is a pricing assumption

`tools/research/varswap_structure_compare.py`, 238 months where **both** structures could be struck
(inner join on entry; no month filled, dropped, or re-weighted). Both are expressed per dollar of posted
capital: variance swap posts `1.5 × K_eff × vega`, put spread posts `width × 100`.

Three columns, not two, because the put spread's backtest credit is **modelled** while the live chain
measured it 42.2 % too generous (modelled 5.86 vs executable 4.12 $/share). The third column re-prices
every month at that ratio (`credit_scale = 0.7032`).

| metric (all 238 months) | var swap | put spread (modelled) | put spread (measured credit) |
|---|---|---|---|
| mean month % | 5.411 | 5.539 | **2.411** |
| annual % | 64.93 | 66.47 | 28.94 |
| Sharpe | 0.586 | 1.179 | **0.513** |
| additive MDD % | −366.21 | −176.65 | −224.71 |
| worst month % | −227.17 | −85.52 | −88.64 |
| months losing >100 % | 7 | 0 | 0 |
| hit rate % | 80.3 | 89.5 | 89.1 |
| recovery months | 67.7 | 31.9 | 93.2 |

Paired difference (var swap minus put spread):

| comparison | mean diff/month % | median diff % | NW t | var swap wins % |
|---|---|---|---|---|
| vs modelled credit | −0.128 | +5.104 | −0.074 | 68.1 |
| vs measured credit | **+2.999** | +8.202 | **1.728** | **73.5** |

**Reading it:**

- Against modelled credit the two structures earn statistically indistinguishable means (paired NW
  t = −0.074). No statement about expected return separates them.
- The spread looks better on Sharpe (1.179 vs 0.586) purely because its credit is inflated 42 %. Cut the
  credit to the measured level and its mean falls by 56 % (5.539 → 2.411) and its Sharpe drops **below**
  the variance swap (0.513 vs 0.586), while the variance swap now wins 73.5 % of months.
- The spread's genuine advantage is **tail shape only**: bounded payoff, worst month −85.5 % vs −227.2 %,
  and 0 months that destroy more than the whole stake against the swap's 7. That advantage survives the
  credit cut and is a property of the structure, not the price.
- Neither is money-ready. Both drawdowns are far past any live limit.

**This supports, and does not overturn, the earlier V2/C5 verdict.** C5 was refuted because its edge
depended on modelled credit; this is the direct measurement of how much.

## 4. Provenance

- Numbers: `research/VAR_SWAP_STRUCTURE_COMPARE_2026-12-01.json`; prose table generated into the sibling
  `.md` by the script itself.
- Engines unchanged: `var_swap_forward.var_swap_trades` (dealer spread 0.75 vol pts, `CAPITAL_MULT` 1.5)
  and `vrp_forward.put_spread_trades` (base skew).
- The `credit_scale` is one live snapshot's ratio applied across twenty years — an approximation, and
  labelled as one. It is still the only column containing a measurement.
- Nothing pushed; commits are local on `fix/litellm-free-first-20261127`.
