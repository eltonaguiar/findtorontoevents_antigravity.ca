# worldclass-intelligence: 8 masked compute steps could fail every write and stay green (#2781)

## What was broken

`.github/workflows/worldclass-intelligence.yml` (on `origin/main` @ `435899453261`) marked eight compute steps
`continue-on-error: true`:

| step | line (before) | writes |
|---|---|---|
| Initialize intelligence tables | 57 | GETs `world_class_intelligence.php` (the schema probe every later write depends on) |
| HMM Regime Detection + Hurst Exponent | 64 | `hmm_regime`, `hurst_exponent` metrics via `action=store` |
| Macro Intelligence (VIX + Cross-Asset) | 72 | `macro_regime`, `vix_term_structure`, `cross_asset_*`, `macro_*` batch |
| Meta-Labeling + Kelly Fractions + Alpha Decay | 80 | `meta_label_model`, `store_kelly`, `store_algo_health` |
| WorldQuant 101 Alphas | 88 | `wq_alpha_composite` + per-alpha metrics |
| Compute Kelly fractions (server-side) | 96 | `action=compute_kelly` (kelly fractions) |
| Compute Alpha Decay + Online Weights | 121 | `action=compute_algo_health` (algo health / online weights) |
| Intelligence Dashboard Summary | 248 | read-only `action=regime` display |

The `always()` **Enrichment summary** only counted `ENRICH_OK`/`ENRICH_FAIL` lines written by the optional
steps 10–10i and 11. None of the eight steps above wrote a marker, so the summary printed
`Enrichment: 8 ok, 0 failed` no matter what happened to them.

Evidence from schedule run **51778121137** (2026-12-25 11:30Z, conclusion `success`, job `160071185636`,
all steps `success`):

```
2026-12-25 11:34:16 [utils] ERROR: POST update_bundles: Error — Forbidden
2026-12-25 11:34:16 [signal_bundles] WARNING: API post: Forbidden
...
##[warning]SM_ADMIN_KEY is not set - admin endpoints will reject this run
...
Enrichment: 8 ok, 0 failed (of 8 recorded)
```

The `Signal Bundle Consolidation` step ran with no `SM_ADMIN_KEY` in its env; `scripts/config.py` therefore
had `ADMIN_KEY = ''`, and `regime.php?action=update_bundles` rejected it. Live probe of the same shape:

```
$ curl -sS -w "\nHTTP %{http_code}\n" "https://findtorontoevents.ca/live-monitor/api/regime.php?action=update_bundles&key="
{"ok":false,"error":"Forbidden"}
HTTP 403
$ curl -sS -w "\nHTTP %{http_code}\n" "https://findtorontoevents.ca/live-monitor/api/world_class_intelligence.php?action=store&key="
{"ok":false,"error":"Invalid key"}
HTTP 403
```

For contrast, run **51845577049** of `worldclass-pipeline.yml` (2026-12-25 20:45Z), which passes
`SM_ADMIN_KEY: ${{ secrets.LIVE_MONITOR_KEY }}` to `signal_bundles.py`, logged:

```
2026-12-25 20:50:22 [utils] INFO: POST update_bundles: OK — {'ok': True, 'stored': 'signal_bundles'}
2026-12-25 20:50:22 [signal_bundles] INFO: Bundle data saved
```

### Required vs optional classification

The eight steps write the intelligence tables/bundles/weights that the `world_class_intelligence.php`
`dashboard`, `regime`, `kelly`, `algo_health` and `get` endpoints serve (`scripts/worldclass/*` and
`scripts/signal_bundles.py` post to `INTEL_API` / `regime.php`). All eight except the dashboard summary are
writes and are **required**. The dashboard summary is a read-only display and stays **optional**.

Additionally, the scripts themselves masked failed writes, so merely removing `continue-on-error` was not
enough:

- `scripts/worldclass/hmm_regime.py` `store_metric()` caught every exception and returned `False`
  (callers ignored it).
- `scripts/worldclass/macro_intelligence.py` `store_metric()` / `store_batch()` caught exceptions and
  returned `False` (callers ignored it).
- `scripts/worldclass/worldquant_alphas.py` `store_metric()` was `requests.post(...)` inside
  `try/except: pass` — no status code or `ok` check at all.
- `scripts/worldclass/meta_labeling.py` `main()` wrapped each `requests.post(...)` in a bare
  `try/except` that only printed, and ignored the GET bodies for the no-trade fallback.
- `scripts/signal_bundles.py` `run_bundle_analysis()` logged a warning for a rejected `update_bundles`
  post and exited 0.

## What changed

`.github/workflows/worldclass-intelligence.yml`:

- Removed `continue-on-error: true` from the seven write steps. Each got a stable `id`
  (`init_tables`, `hmm_regime`, `macro_intelligence`, `meta_labeling`, `worldquant_alphas`,
  `kelly_fractions`, `alpha_decay`, `signal_bundles`) and `if: ${{ !cancelled() }}` so an earlier failure
  does not hide later outcomes from the summary.
- The eight write steps now pass `SM_ADMIN_KEY: ${{ secrets.LIVE_MONITOR_KEY }}` where they did not
  (notably Signal Bundle Consolidation, which was missing it in run 51778121137). The workflow's "Initialize
  intelligence tables" step now uses `curl -fsS` and asserts `{"ok": true}`.
- The Kelly and Alpha Decay curl steps now use `curl -fsS`, fail when the secret is missing or the API
  returns `{"ok": false}` / non-2xx, and print the response.
- `Intelligence Dashboard Summary` keeps the run non-fatal explicitly: no `continue-on-error`, `curl -fsS`
  and `::warning` + `exit 0` on read failure; labelled OPTIONAL in a comment.
- `Enrichment summary` (`if: always()`) now receives each required step's outcome via
  `steps.<id>.outcome` in `env`, prints a per-step table, and exits 1 with
  `::error title=worldclass required::` if any required step's outcome is not `success`. Optional
  `ENRICH_*` markers are still counted and warned about, but do not redden the run.
- Removed the stale baseline entries for `worldclass-intelligence.yml` from
  `docs/silent_continue_on_error_baseline.json` (8 pins) and `.github/masking_manifest.yaml` (1 entry),
  so the ratchets match the new state.

Scripts:

- `scripts/worldclass/hmm_regime.py`, `macro_intelligence.py`, `worldquant_alphas.py`, `meta_labeling.py`:
  write helpers now raise (`RuntimeError` / `StoreError`) on HTTP >= 400, non-JSON, or `{"ok": false}`.
  `hmm_regime.main()` fails if no asset produced data; `macro_intelligence.main()` fails if no indicators
  were fetched; `worldquant_alphas.main()` fails if zero composites were stored.
- `scripts/signal_bundles.py`: `run_bundle_analysis()` raises `SystemExit` when `update_bundles` is rejected.
- `scripts/worldclass/config.py`: `ADMIN_KEY` now prefers `SM_ADMIN_KEY` from the environment and falls back
  to the existing literal, matching `scripts/config.py` and the workflow's secret wiring.

New contract test `tests/test_worldclass_intelligence_required_steps.py` pins the workflow structure, runs
the embedded summary script against synthetic outcome environments, and asserts each write helper raises on a
rejected write.

## Verification

```
$ actionlint -no-color -shellcheck= .github/workflows/worldclass-intelligence.yml
actionlint exit=0

$ python tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json --verify
silent-continue-on-error: 131 silent, 49 annotating (180 total), baseline 136
[notice] baseline has 5 entries that no longer match a silent step - remove them so the ratchet shrinks
  stale: cross-aggregator.yml::aggregate::push-signal-aggregator-picks-to-audit-trail
  ...
  stale: sec-edgar-fetch.yml::sec-fetch::fetch-13f-filings-weekly
silent exit=0

$ python scripts/lint_workflow_masking.py --fail-on-new
[masking-lint] 64 workflows with continue-on-error; 13 silent (13 baselined, 0 NEW)
masking exit=0

$ python -m pytest tests/test_worldclass_intelligence_required_steps.py -q
28 passed in 3.79s

$ PYTHONPATH=<yfinance stub> python -m pytest tests/test_hmm_regime_ingest_payload.py tests/test_worldclass_intelligence_required_steps.py -q
31 passed in 4.72s

$ PYTHONPATH=<yfinance stub> python -m pytest tests/test_hmm_regime_ingest_payload.py tests/test_worldclass_intelligence_required_steps.py tests/test_lint_workflow_masking.py tests/test_workflow_lint_gate.py tests/test_schedule_guard_invariant.py tests/test_gha_workflow_census_branch.py -q
88 passed in 11.57s
```

The summary script was also run with the repository's Git bash against synthetic outcome environments:
all-8-success → rc 0; one required failure → rc 1 with `[FAIL] Signal Bundle Consolidation: failure` and
`::error title=worldclass required::`; all-8-failure → rc 1 listing all eight; one skipped required → rc 1;
optional-only failure → rc 0 with the aggregated optional warning. All 20 `run:` blocks in the workflow
pass `bash -n`.

The pre-existing `tests/test_hmm_regime_ingest_payload.py` cannot be collected on this machine because
`yfinance` is not installed (`ModuleNotFoundError: No module named 'yfinance'`); that is unrelated to this
change and the file was not modified.

## Review follow-up (PR #2783 review comment 8084914184)

- **Test isolation (medium):** `tests/test_worldclass_intelligence_required_steps.py` now loads every script
  with `importlib.util.spec_from_file_location` under a private name (`_wt2781_under_test_<stem>`) and never
  registers it in `sys.modules`; `config`/`utils`/`sys.path` are restored in `finally`. Previously
  `_load_worldclass` called `importlib.import_module("hmm_regime")`, which collided with the pre-existing
  `tests/test_hmm_regime_ingest_payload.py` (which keeps `scripts/hmm_regime.py` as `sys.modules['hmm_regime']`
  at collection time), causing 2 failures when both files ran in one pytest process, and leaked 5 modules at
  exit. A new test pins the non-clobber/non-leak behaviour.
- **Dashboard JSON parse (low):** the `Intelligence Dashboard Summary` python block wraps `json.load` in
  `try/except (ValueError, OSError)` and prints `::warning title=worldclass dashboard::...` + `sys.exit(0)` on
  a non-JSON/unreadable body; non-dict JSON is also handled. Tests now execute the workflow's real `run` block
  against a shadowed `curl` function and assert exit code 0, the warnings, and no traceback for: HTTP 200
  non-JSON, `{"ok": false}`, curl failure, and a successful regime body.

## Not changed / follow-ups

- The optional steps 10–10i and 11 still record `ENRICH_OK`/`ENRICH_FAIL` and warn; they are genuinely optional
  enrichment and remain non-fatal. Their script-level write failures (e.g. congress_tracker's 403s from the
  third-party house/senate-stock-watcher S3 buckets) do not write required intelligence tables.
- The third-party S3 403s (`house-stock-watcher-data` / `senate-stock-watcher-data`) are in the optional
  `congress_tracker.py` step and are logged as warnings by its own code; the step still reports success when
  both feeds fail. This is a separate data-source availability issue, not a masked intelligence write.
- Existing stale entries in the silent-step baseline (5 unrelated workflows) were left untouched.
