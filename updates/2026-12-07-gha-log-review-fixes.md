# Four defects from the full GHA log review, fixed

Date: 2026-12-07
Source: `reports/gha_tracker/gha_job_tracker.sqlite3` (415 workflows, 1,072 runs,
1,191 jobs, 1,126 logs mined, 174 findings) — see
`updates/2026-12-07-gha-full-log-review.md` for the survey itself.

Each defect below was reported by a **green** workflow. That is the point of the
exercise: a passing badge was not evidence that the step did anything.

---

## 1. Equities were routed to crypto klines providers

**Symptom** (174 findings, repeated in `alpha-engine-fast.yml`,
`alpha-engine-live.yml`, `dynamic-alpha-engine.yml`):

```
[RIDER KLINES] CryptoCompare failed for SPY: HTTP Error 401: Unauthorized
[RIDER KLINES] CryptoCompare failed for QUBT: HTTP Error 401: Unauthorized
```

**Cause.** `alpha_engine/momentum_rider_strategy.py::_fetch_klines()` normalised
any symbol by appending `USDT`:

```python
base_sym = symbol.replace("-USD", "USDT").replace("=X", "")
if not base_sym.endswith("USDT"):
    base_sym = base_sym + "USDT"
```

so `AMD` became `AMDUSDT` and `EURUSD=X` became `EURUSDUSDT`. The function then
tried **three** crypto exchanges in turn (Binance → KuCoin → CryptoCompare).
None of them can serve an equity, so every non-crypto pick produced three
guaranteed failures, of which only the last (the 401) was visible. The pick then
fell through to neutral defaults, and nothing distinguished "no data" from
"flat momentum".

**Fix.** Classify before normalising, using the repo's existing
`alpha_engine/config.py::detect_asset_class()`, and return early for anything
that is not crypto, logging once per symbol (a 20-pick scan would otherwise log
20 identical lines per run):

```
[RIDER KLINES] skip AMD: asset_class=equity; Binance/KuCoin/CryptoCompare serve crypto only
```

`config` is already imported at module scope with a fallback for standalone use,
so the classifier is added to that import and given a minimal stand-in in the
fallback branch.

**Verification.** `tests/test_momentum_rider_asset_routing.py` — 10 tests. The
network is monkeypatched to raise if touched, so the equity cases prove *no
provider is called at all*; the crypto case proves the feeds still work.

---

## 2. `signal-recorder` tracked a delisted ticker and could not fail

**Symptom** (green run, 2026-12-02):

```
MATICUSDT/1h: Exchange or symbol not found.
MATICUSDT/4h: Exchange or symbol not found.
MATICUSDT/1d: Exchange or symbol not found.
```

**Cause.** Two separate problems.

- `MATIC` was renamed to `POL` (Polygon migration) and is delisted on BINANCE, so
  every timeframe failed — for months.
- `signal_recorder/tv_technicals.py` appended each failure to `stats["errors"]`,
  printed the first five, and **exited 0 unconditionally**. A dead symbol and a
  healthy run were indistinguishable, and so were a recorder that logged 48
  signals and one that logged none.

**Fix.**

- `MATICUSDT` → `POLUSDT` in `CRYPTO_SYMBOLS`.
- Track failures per symbol. A symbol that fails on **every** timeframe does not
  resolve at all (renamed, delisted, wrong exchange) — that is not a transient
  error, so it is reported as `unresolved` rather than as a per-timeframe error.
- `exit_code_for(stats)` returns 1 when any symbol is unresolved or when zero
  signals were logged, printing `SYMBOL_UNRESOLVED: ...` / `NO_SIGNALS_RECORDED: ...`.
  It is a pure function so the decision is testable without a subprocess.
- All errors are printed, not the first five.

**Verification.** `tests/test_signal_recorder_symbols.py` — 5 tests: POL present
and MATIC absent; a delisted symbol yields `unresolved_symbols == ["MATICUSDT"]`
and exit 1; a single-timeframe failure is *not* treated as unresolved; zero
signals exits 1; a healthy run exits 0.

**Deliberately not changed:** the other ~20 modules that still list `MATICUSDT`
in their universes (`slippage_model.py`, `crypto_enhancement_pack.py`,
`micro_breakout_detector.py`, …). They have the same latent dead symbol, but each
needs its own decision (some are backtest-only and harmless), and widening this
change would have mixed an unrelated refactor into a workflow fix.

---

## 3. `hc-parity` weekly workflow: the one divergent pick

**Symptom.** Run `47860290193`, `picks=3500 divergent=1`, exit 1.

Exactly one pick out of 3,500:

```
commodity_rsi_divergence::BZ=F::2026-12-01   js=None (rejected)   py=grade-a (passed)
```

**Cause.** Gate 7c in `audit_dashboard/hc_filter.js`:

```js
if (assetClass === 'COMMODITY') {
    var commConfMin = Number(params.commodityConfidenceMin) || 0;
    if (commConfMin > 0 && cf < commConfMin) return false;
}
```

`commodityConfidenceMin` is `0.55` (an embedded JS default, 2026-05-17: COT
strategies — the best COMMODITY edge — emit at 0.55-0.67, and a 0.60 floor cut
17.2% of `cot_positioning` picks at WR=80%/PF=4.94). The BZ=F pick has
confidence **0.52**.

The Python port (`tools/hc_gates_python.py`) never implemented this gate, so it
passed every COMMODITY pick the JS evaluator rejects. `tools/dashboard_hc_rules.py`,
a second Python mirror, had the same omission.

**Fix.** The JS evaluator is the production authority (it renders the dashboard),
so the port matches it rather than the reverse:

- Gate 7c implemented in `tools/hc_gates_python.py` and `tools/dashboard_hc_rules.py`.
- `commodityConfidenceMin: 0.55` moved into `config/hc_gate_params.json` so both
  implementations read one value instead of the JS embedding its own.
- The gate stays disabled when the param is absent (`commConfMin > 0` guard), so
  parameter-only test fixtures are unaffected.

**Verification.** `python3 tools/hc_parity_test.py` → `picks=3500 divergent=0`.
`tests/test_hc_commodity_confidence_gate.py` — 5 tests pinning the real
divergent row at 0.52 (rejected), 0.55 and 0.56 (accepted), a non-COMMODITY class
at 0.52 (unaffected), the param's presence in the live config, and the
disabled-when-absent behaviour. `tests/test_dashboard_hc_rules.py` unchanged at
43 passed.

---

## 4. The asset-class mistag producer (RIOT/TSLA as crypto)

**Symptom** (`mysql-trading-sync`, green run):

```
STOCKS#7 mistag override: pick ... symbol=RIOT upstream category=crypto but classifier=equity
STOCKS#7 mistag override: pick ... symbol=TSLA upstream category=crypto but classifier=equity
asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX
```

**Cause.** `alpha_engine/inverse_strategies.py:492` built each inverse pick with

```python
"category": pick.get("category", "crypto"),
```

so any source pick that carried no category became crypto regardless of symbol.
The inverse universe is not crypto-only — `VNQ`, `RIOT`, `TSLA`, `YM=F`, `SI=F`,
`CADJPY=X` all appear in `alpha_engine/data/inverse_picks.json`.

`mysql_trading_sync.py` already had a defense-in-depth override that corrected the
row at INSERT time (and logged the WARNING above), which is why the data landed
correctly. But every consumer that did **not** re-classify — the CRYPTO book's
WR/PF/DSR inputs, anything reading `inverse_picks.json` directly — inherited the
wrong class. Correcting it downstream of the producer is why it recurred.

**Fix.** `_derive_category(pick, symbol)` in `inverse_strategies.py`: a declared
`category`/`asset_class` still wins (a producer that states its intent is not
overruled), otherwise the symbol decides via `detect_asset_class()`, and only an
unclassifiable symbol falls back to `crypto`.

**Verification.** `tests/test_inverse_pick_category.py` — 13 tests: RIOT/TSLA/
AAPL → equity, VNQ/SPY → etf, CADJPY=X/NZDUSD=X → forex, YM=F → futures,
SI=F → commodity (the classifier ranks commodity above futures by design),
BTCUSDT/ETHUSDT → crypto, declared category wins, unclassifiable symbol defaults
to crypto. `tests/test_stocks_7_classifier_override.py` (the existing sync-side
guard) still 16 passed.

---

## 5. `test_pbo_gate.py` had been red on main since the artifact landed

**Symptom.** `CI Tests` failed on PR #1562 at the PBO acceptance step:

```
no PBO artifact caps CANDIDATE at OBSERVE                FAIL
```

Reproduced on a **clean `origin/main` worktree**, so the PR did not cause it —
but it blocks every PR until fixed.

**Cause.** The case is named "no PBO artifact" and called
`pbo_gate.apply(..., artifact=None)`. That parameter does not mean "no artifact";
it means "load the default", and `docs/strategy_hub/pbo_cscv.json` is committed.
So the test loaded the real artifact, found row `A` in its CSCV matrix, and
correctly left the row at CANDIDATE — the assertion then failed. The gate code is
right; the test was testing the wrong thing.

**Fix.** Patch `pbo_gate.load_valid` to return `(None, ["pbo artifact unavailable"])`
for that case only, restoring it in a `finally`. The case now exercises the
no-artifact branch it names, and the other six cases (which pass an explicit
artifact) are untouched.

**Verification.** `python3 tests/test_pbo_gate.py` → 7/7 PASS, exit 0, both on the
branch and on clean main.

---

## Cross-cutting note for reviewers

Three of these four defects shared one shape: **a Python reimplementation that
drifted from the JS or SQL authority it mirrors**. `hc_gates_python.py` is a port
of `hc_filter.js`; `inverse_strategies.py` re-derived a field the sync also
derives; the rider assumed one asset class for every symbol. When adding a gate
or a label on one side of a mirror, add it to every copy in the same change, and
give the mirror a test that pins the value — otherwise the divergence is only
found by a weekly job that fails a week later, on one row out of 3,500.

Tracker guidance for other agents: `reports/gha_tracker/README_FOR_AGENTS.md`.
