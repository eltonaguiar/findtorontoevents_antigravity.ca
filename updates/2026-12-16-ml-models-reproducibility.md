# ML models reproducibility — closing issue #2304 (2026-12-16)

Branch: `openhands-ml-models` (worktree `E:\fhbt-wts\ml-models`, cut from `origin/main` @ `89c4d4a3e1448`). Local commits only, no push, no PR.

## What was broken

1. **`ml-forward-test.yml` was a permanent no-op.** Its precondition step counted
   `ml_crypto_predictor/enhanced_models/models/*.joblib`. `.gitignore:258` ignores that
   glob (1,746 files / 3.6 GB, dropped in the 2026-05-25 bloat fix v4), so on a fresh
   GitHub runner `MODEL_COUNT` is always 0 and the job exits 1 before the prediction
   cycle (`python -m ml_crypto_predictor.enhanced_models.main live-picks`) can run.
   As of 2026-12-16 the gate fails loudly (issue #2304 part 3 landed earlier) — the
   latest run `49688154439` is red on `Verify models exist`.
2. **No workflow persisted the models anywhere.** `enhanced-ml-crypto.yml` retrains at
   02:38 UTC and `ml-monthly-retrain.yml` retrains monthly, but both only `git add` the
   gitignored dir (stages nothing) and neither uses `actions/cache` or
   `actions/upload-artifact`. Each runner starts empty.
3. **`live_picks/` is gitignored twice** (`.gitignore:446` and `:514`), so
   `Commit forward-test results` (`git add ml_crypto_predictor/enhanced_models/live_picks/`)
   could never stage anything, and the tracker started with `active_picks.json == []`
   and `closed_picks.json == []` on every run — no forward WR tracking was possible even
   if a prediction had run.
4. **`ml-feedback-retrain.yml` threw away its model.** `feedback_trainer` writes
   `models/outcome_feedback_model.joblib` (~2.7 MB) -> `model_exists = os.path.exists(...)`
   is False on the next run -> retrains every 12 h -> the commit step `git add`s the same
   gitignored path (stages only `feedback_data/*.json`).
5. **`ml-feedback-loop.yml` never stopped dispatching.** `Commit drift state` re-added
   `ml_battleground/retrain_trigger.json` every run, so the circuit-breaker trigger never
   cleared and `peter-evans/repository-dispatch` fired `ml-retrain-triggered` every 6 h.
   **No workflow in the repo declared `on: repository_dispatch`** — the dispatch had no
   listener.
6. **`reset_baseline()` returned early** when fewer than 15 closed picks existed in the
   7-day window, before clearing the trigger — so even calling it did not clear the file.

## Pipeline — how the 1,746 models are supposed to be produced

```mermaid
flowchart TD
    A["Keyless public OHLCV<br/>api.binance.com/api/v3/klines<br/>api1..4 mirrors, fapi.binance.com/fapi/v1/klines<br/>www.okx.com/api/v5/market/{candles,history-candles}"] --> B["data_fetcher.fetch_klines / fetch_training_data<br/>(ml_crypto_predictor/enhanced_models/data_fetcher.py)<br/>cache: data/klines/&lt;SYM&gt;_&lt;tf&gt;_&lt;limit&gt;.parquet"]
    C["context: fetch_fear_greed()<br/>api.alternative.me/fng/ (keyless)"] --> E
    D["context: fetch_funding_rates()<br/>fapi.binance.com/fapi/v1/premiumIndex<br/>(OKX fallback, keyless)"] --> E
    B --> E["feature_engine.build_features(df, btc_df, fear_greed, funding)<br/>69 v1 columns"]
    E --> F["feature_engine.build_target(...)<br/>ATR triple-barrier -> 0/1 label"]
    F --> G["model_trainer.train_all_variants_for_pair<br/>A_xgboost, B_lightgbm, C_random_forest, D_ensemble_stack<br/>StandardScaler + 75/25 purged split"]
    G --> H["models/&lt;PAIR&gt;_&lt;tf&gt;_&lt;variant&gt;.joblib<br/>models/&lt;PAIR&gt;_&lt;tf&gt;_scaler.joblib<br/>models/meta_&lt;PAIR&gt;_&lt;tf&gt;.joblib"]
    G --> I["meta_labeler.train_meta_model (M2)"]
    H --> J["entry: python -m ml_crypto_predictor.enhanced_models.main train<br/>30 pairs x 3 tf x 4 variants = 360 (massive: 600+)"]
    J --> K["enhanced-ml-crypto.yml (02:38 UTC train-quick)<br/>ml-monthly-retrain.yml (1st of month: train)"]
    H --> L["live_picks_tracker.generate_predictions<br/>main live-picks (gated on MODEL_COUNT >= 10)<br/>-> live_picks/{active,closed,all}_picks.json"]
    L --> M["ml-forward-test.yml cron 55 */4"]
    S["closed_picks across systems<br/>alpha_engine, battleground, KIMI, mercury2,<br/>ml_battleground/system_*, live_picks/closed_picks.json"] --> N["feedback_trainer -> models/outcome_feedback_model.joblib"]
    N --> O["ml-feedback-retrain.yml cron 14 */12"]
    O --> P["feedback_data/feedback_training_report.json"]
    P --> Q["ml-feedback-loop.yml cron 15 */6<br/>.. -> retrain_trigger.json -> repository_dispatch"]
```

### Are the trainer's data inputs keyless?

Yes — `data_fetcher.py` uses Binance public `/api/v3/klines` (no key), then OKX public
`/api/v5/market/candles` + `history-candles` (no key) on 451/403 (US runners get 451 from
Binance), then `shared.multi_source_fetcher`. `fetch_fear_greed` (`api.alternative.me/fng/`)
and `fetch_funding_rates` (`/fapi/v1/premiumIndex`, OKX `/api/v5/public/funding-rate`) are
also public.

Gap: on a geo-blocked runner `data_fetcher` only tries `api.binance.com` (no mirror rotation)
before falling back to OKX, and its OKX path caps at 6,000 bars. **`tools/ml_models/keyless_crypto_bars.py`**
adds the mirror chain `api.binance.com -> api1..api4`, `fapi.binance.com -> fapi1..3`, and OKX,
with explicit pagination and the trainer's parquet cache layout. `train_models.py` tries the
adapter first and falls back to `data_fetcher.fetch_klines`.

## What this branch adds

| File | Purpose |
|------|---------|
| `tools/ml_models/keyless_crypto_bars.py` | Keyless OHLCV adapter: Binance spot mirror chain -> Binance futures -> OKX candles/history-candles. Injectable `getter` for offline tests. Writes `<SYM>_<tf>_<limit>.parquet` into `data/klines/` (the path `data_fetcher.fetch_klines` reads back). |
| `tools/ml_models/manifest.py` | Manifest schema + `sha256_file`, `build_model_entry`, `build_manifest`, `summarise`, `validate_manifest`, and a `python -m tools.ml_models.manifest verify --manifest ... --models-dir ...` CLI. Stdlib only. |
| `tools/ml_models/train_models.py` | Trains a small documented subset (default `BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT` x `1h,4h` x 3 variants = 24 models, seed 42, 3000 bars) through the real `train_all_variants_for_pair` / `build_features` / `build_target`, seeds XGB/LGB (`random_state` in a copy of `MODEL_VARIANTS`) and the RF (wrapper, since `_build_rf_model` hard-codes `random_state=42`), writes `model_manifest.json`, exits 1 if < 10 models. |
| `tests/test_ml_models_keyless_adapter.py` | 14 offline tests: parsing, mirror rotation, pagination (Binance + OKX), futures path, `end_time_ms`, error propagation, cache roundtrip. |
| `tests/test_ml_models_manifest.py` | 12 offline tests: identity, entry fields, summarise, validate (missing file, sha mismatch, duplicate identity, count mismatch, empty), CLI roundtrip. |
| `tests/test_ml_models_feedback_chain.py` | 15 tests: `clear_retrain_trigger`, `reset_baseline` clearing the trigger with <15 picks, and workflow invariants for all four workflows. |

### Workflow changes

**`ml-forward-test.yml`** (the permanent no-op)
- `actions/cache/restore@v6` -> `models/` with `restore-keys: enhanced-models-forward-v1-`.
- Precondition step: if `MODEL_COUNT < 10`, runs
  `python tools/ml_models/train_models.py --pairs BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT --timeframes 1h,4h --bars 3000 --seed 42`
  (still exits 1 if < 10 afterwards). Sets `bootstrapped=true` + `model_count`.
- `actions/cache/save@v6` of `models/` when it bootstrapped; `actions/upload-artifact@v7`
  of `model_manifest.json` always.
- `live_picks/` state: `actions/cache/restore@v6` / `save@v6` (`enhanced-live-picks-v1-`)
  because the dir is gitignored. The dead `Commit forward-test results` git commit/push
  step (could only ever stage nothing) is replaced by a cache save + `actions/upload-artifact@v7`
  of `live_picks/` + a summary step.
- "Loading 1,745 models" banner replaced with the actual `model_count`.

**`ml-feedback-retrain.yml`**
- Restore `models/outcome_feedback_model.joblib` from `actions/cache/restore@v6`
  (`ml-feedback-model-v1-`) BEFORE the `model_exists` check, so the check is real.
- After the trainer: fail if the joblib is missing/empty; save it to cache + upload as
  artifact; stop `git add`-ing the gitignored joblib (only `feedback_data/` is committed).

**`ml-feedback-loop.yml`**
- `Commit drift state` now `git rm --ignore-unmatch`s `retrain_trigger.json` after the
  dispatch step (one-shot trigger) instead of re-adding it; push failure now exits 1
  instead of falling through green.
- Dispatch step passes `token: ${{ secrets.GH_PAT || github.token }}` explicitly.

**`ml-battleground-retrain.yml`**
- Adds `on: repository_dispatch: types: [ml-retrain-triggered]` — first listener in the repo.
- New step before the commit: `clear_retrain_trigger()` + `reset_baseline()` (consumes the
  trigger; safe on the scheduled run) and stages the trigger deletion.

**`ml_battleground/shared/feedback_loop.py`**
- New `clear_retrain_trigger() -> bool`; `reset_baseline()` calls it FIRST, before the
  early return for `< MIN_PICKS_FOR_EVALUATION`.

## Artifact strategy (no binaries in git)

- `.gitignore` is **unchanged** — `models/*.joblib` and `live_picks/` stay ignored. No
  1,746 binaries, no 2.7 MB feedback model, no picks state committed.
- **Models**: Actions cache, branch-scoped, prefix `enhanced-models-forward-v1-`. Every
  save uses `github.run_id`, restore picks the newest via `restore-keys`. The 4-hourly
  restore refreshes cache recency, so it is not evicted by the 7-day idle rule. Cold
  cache -> automatic bootstrap (~4 min) -> save.
- **Manifest**: `actions/upload-artifact@v7` (`enhanced-models-manifest-<run_number>`,
  30-day retention), and the manifest itself is written inside the cached `models/` dir.
- **Feedback model**: cache prefix `ml-feedback-model-v1-` + artifact
  `ml-feedback-model-<run_number>`.
- **live_picks state**: cache prefix `enhanced-live-picks-v1-` + artifact
  `enhanced-live-picks-<run_number>`.

## How many models a CI run can train

CI bootstrap config: 4 pairs x 2 timeframes x 3 variants = **24 models + 8 scalers = 32 joblib**
(≥ 10 gate, so `live-picks` runs).

Measured proof run (local, this worktree, `--pairs BTCUSDT,ETHUSDT --timeframes 1h,4h --bars 3000 --seed 42`):
- **12 models + 4 scalers = 16 `.joblib`, 17.1 MB, 115.4 s** (2 pairs x 2 tf x A/B/C).
- Extrapolating the 4-pair CI config: ~230 s (~4 min) — comfortably inside the 30-minute
  job timeout and far below the 1,746-model / 3.6 GB full suite.
- Manifest: `bars_requested=3000`, window `2026-08-13T06:00Z .. 2026-12-16T05:00Z` (1h),
  seed 42, sha256 + size per file, `train_samples=2039`, `test_samples=660`.
- End-to-end prediction proof: with the 12 proof models in `models/`, `python -m
  ml_crypto_predictor.enhanced_models.main live-picks` printed
  `Generated: 4 predictions`, `Added to active: 2` (ETHUSDT 1h BUY prob 0.79 HIGH,
  BTCUSDT 4h BUY prob 0.72 MEDIUM). That is the previously-unreachable forward-test
  path running end to end. Proof artifacts were deleted afterwards, not committed.
- Tests: `pytest tests/test_ml_models_keyless_adapter.py tests/test_ml_models_manifest.py
  tests/test_ml_models_feedback_chain.py tests/test_action_pin_baseline.py` -> **50 passed**.

### Pre-existing trainer defects observed during the proof run (not fixed here)

- `D_ensemble_stack` fails on every pair: `Must have at least 1 validation dataset for
  early stopping` (the stacking base XGBoost is built with `early_stopping_rounds` but
  `StackingClassifier.fit` passes no `eval_set`). So the proof produced A/B/C only.
- `META` meta-labeler skipped: `cross_val_predict only works for partitions` with
  `TimeSeriesSplit(n_splits=5)` on an already-scaled `X_train`.
- With the v1-only 69-column feature frame (same as the live predictor), proof AUCs were
  ~0.40-0.59 — i.e. these models are plumbing/bootstrap evidence, not a claimed edge.

## Remaining owner decisions

1. **Storage location for the production 1,746 models** — Actions cache/artifact (what this
   branch does for the CI subset), Git LFS, or an external object store. The cache is
   branch-scoped and 7-day-idle-evictable; a cold cache now costs ~4 min of retraining, but
   it is not a durable archive.
2. **Whether to keep `.gitignore:258`** — recommended yes for the 3.6 GB suite; if the owner
   wants a small vetted subset tracked in git, that needs a negation rule
   (`!models/<exact file>`) since git cannot re-include files in an ignored dir without
   parent `/*` ignores.
3. **`live_picks/` is ignored in two places (`.gitignore:446` and `:514`)** — this branch
   persists it in the Actions cache. The alternative is to un-ignore `live_picks/` (at
   least `active_picks.json`, `closed_picks.json`, `forward_stats.json`) so forward-test
   results are visible in the repo and to the downstream readers
   (`alpha_engine/ml_strategy_reviver.py`, `audit_trail`, `cross_aggregation`).
4. **Variant D (stacking) + M2 meta-labeler** — fix the XGBoost 3.x early-stopping path in
   `train_stacking_model` and the `TimeSeriesSplit` use in `cross_val_predict`, or drop
   variant D from the suite.
5. **Workflow name / schedule** — the workflow is still titled "ML Forward Test 1745 Models"
   and runs 4x/day; with the 24-model bootstrap the name is now aspirational. Decide whether
   to expand the subset (e.g. add 15m/1d, more pairs) or rename.
6. **Feedback-loop drift monitors** — all six report `{'status': 'no_data', 'samples': 0}`
   because no code path calls `DriftMonitor.update()`; the emergency path (8 consecutive
   losses) is what actually fires the trigger today.
7. **`retrain_trigger.json` is still tracked on main** and is listed in
   `tools/assert_model_freshness.py` `TRACKED_ARTIFACTS` as an artifact with `trained_at`.
   It will be deleted by the first `ml-feedback-loop` run after this branch lands; the
   freshness entry should be removed then.
