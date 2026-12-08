# Three more reachable undefined names: `np`, three htf constants, `logger`/`log`

Card `t_3d03f6e2`. Issue [#1551](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1551).
Evidence: [`f821_undefined_names_np_htf_logger.json`](f821_undefined_names_np_htf_logger.json),
reachability-sorted scan: [`f821_reachability.json`](f821_reachability.json).

All three files import cleanly on `main`. That is the defect: the undefined names sit in
function bodies, and every caller that matters catches the resulting `NameError` and
continues.

## 1. `scripts/send_top_picks_now.py` — `np`, 15 sites

The bootstrap confidence interval and the Sharpe/GARCH volatility fallback are written
against numpy array ops with numpy never imported, on the script that publishes picks.

    before:  NameError: name 'np' is not defined  (L330, _bootstrap_confidence_interval)
    after:   bootstrap 95% CI for annualised Sharpe: [-2.0559, 4.7679] (1000 resamples)
             annualised Sharpe 1.2637 · annualised volatility 0.3444

Fix: `import numpy as np` (one line — `statistics` cannot do the resampling).

## 2. `alpha_engine/htf_confirmation.py` — `RATE_LIMIT_SECONDS`, `BINANCE_MIRRORS`, `_COINGECKO_IDS`

The three things that let the module survive a rate limit or an exchange outage were all
undefined, along with `_last_api_call`, which `_rate_limit()` declares `global` and the
module never initialised.

    before:  NameError: name 'RATE_LIMIT_SECONDS' is not defined  (L79, _rate_limit)
    after:   1st call 0.0000s (no sleep), 2nd call 0.5003s (slept 0.500s, RATE_LIMIT_SECONDS=0.5)
             https://api.binance.com -> HTTP 451; https://api1.binance.com served 1 candle(s)
               [htf_confirmation] All Binance mirrors failed for BTCUSDT: HTTP Error 451: Unavailable For Legal Reasons
               [htf_confirmation] CoinGecko fallback OK for BTCUSDT: 1 candles

That is not only a local win. `scanner.py:2574` imports `apply_htf_filter` inside
`try/except Exception`, and the filter itself catches per symbol — so the `NameError` was
swallowed twice and **the filter was dead, silently**:

    main:    [htf_confirmation] Fetched HTF for 0 symbols | penalized=0, boosted=0 out of 2 picks
             BTCUSDT NEUTRAL 0.70 · ETHUSDT NEUTRAL 0.70
    branch:  [htf_confirmation] Fetched HTF for 2 symbols | penalized=1, boosted=1 out of 2 picks
             BTCUSDT BULLISH 0.75 (+0.05, uptrend confirms a BUY) · ETHUSDT BEARISH 0.60 (-0.10, penalised)

Every pick in production was tagged `htf_bias=neutral` with its confidence untouched —
the same silent-degradation shape as the `pd` defect, from four missing constants.

`_COINGECKO_IDS` is keyed by Binance *pair* (`BTCUSDT`), because `_to_binance_symbol()`
hands the fallback a pair: a base-asset-keyed map (like `api_failover._COINGECKO_IDS`,
keyed `BTC`) would have returned `None` and silently produced `[]` — the same bug with a
green log.

## 3. `alpha_engine/scanner.py` — `logger` / `log`, and 15 more names

22 findings: `logger` 5, `log` 2, `urllib` 8, `symbol` 2, `_update_leaderboard` /
`_apply_leaderboard` / `_HAS_STRATEGY_LEADERBOARD` 5. Fixed on the stacked branch
(PR #1616) rather than re-fixed here — same file, same defect class. This branch re-proves
it (`ruff --select F821` → 0, plus an AST test that walks module-level `try`/`if` blocks
for the bindings).

## Tests

`tests/test_f821_undefined_names.py`, 9 tests, each driving the real path with a stub
(numpy arrays, a fake `urlopen`, a stubbed `apply_htf_filter` network). **8 of them fail on
`main` at `cab06cf9`**; the ninth pins the baseline file and can only exist on a branch
that has one:

    main (cab06cf9):  8 failed, 1 skipped in 2.28s
    this branch:      9 passed

The scanner group is static on purpose: importing `alpha_engine.scanner` pulls ~200
strategy modules and one of them closes `sys.stderr` on Windows, killing the interpreter
before any assertion can run.

## The gate, sorted by reachability

`tools/f821_gate.py` (PR #1616) answers "did this change add an undefined name?". It does
not answer "which of these findings can hurt". `tools/f821_reachability_report.py` walks
the workflows → entrypoints → two import hops and sorts the gate's findings:

    main (cab06cf9):  223 findings — 123 REACHABLE (23 files) / 100 unreached
    this branch:      151 findings —  51 REACHABLE (20 files) / 100 unreached

72 findings removed, all 72 of them reachable. The 100 unreached ones are untouched:
nothing in the repo runs those files, and they should not compete for attention with
`audit_trail/quality_gates.py` (21, tracer artefacts) or `genome/revive_stale_systems.py`
(5) which are what remains reachable.

The original triage reported `221 / 122 reachable / 99 unreached`; re-running the method on
today's `main` reads `223 / 123 / 100` — two findings and one workflow landed upstream
since.

Baseline: `170 findings / 95 pairs` → `151 / 91`, with the four stale entries
(`np` 15, `RATE_LIMIT_SECONDS` 2, `BINANCE_MIRRORS` 1, `_COINGECKO_IDS` 1) shrunk out
rather than regenerated over.
