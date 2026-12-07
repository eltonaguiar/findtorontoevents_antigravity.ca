# Strategy frontier: the gate was counting overlapping trades as independent

**Date:** 2026-12-07
**Files:** `tools/strategy_frontier_loop.py`, `tools/registry_measure.py`
**Tests:** `tests/test_strategy_frontier_gate.py` (7 passing)
**Evidence:** `reports/frontier/survivor_reaudit.md`, `reports/frontier/LATEST.md`

## What was broken

The `*/20` frontier loop (`tools/strategy_frontier_loop.py`) had tested 1,038 specs
and was advertising 28 "survivors" of a Bonferroni gate (`t >= 4.06`). Three
defects made that list less trustworthy than it looked:

1. **Overlapping trades were counted as independent observations.** `xs_momentum`
   enters monthly and holds 21–63 bars, so 2–3 positions per symbol are open at
   once. On `equity_us` with `top_k=2` that is up to six concurrent positions
   across three names. `stats()` divides by `sqrt(n)` over raw trades, so the
   overlap inflates t by roughly `sqrt(overlap)`.
2. **The gate's bootstrap CI was computed over all trades, not OOS trades.**
   In-sample trades dominate that sample, so a "CI lower bound > 0" check was
   mostly re-confirming the in-sample mean and barely constrained the forward claim.
3. **The digest printed every tested row as `pass`.** The verdict column was
   `"SURVIVOR" if passed else "pass"`, so failures and no-data rows were all shown
   as passes — the same green-badge dishonesty this repo has been fixing elsewhere.

Two smaller defects: `--report` overwrote the last batch table with a false
"queue is empty" line, and the survivor list silently printed a `[-10:]` cut while
the header claimed a different count.

## What changed

### `strategy_frontier_loop.py`

* **`_clustered_t(trades)`** — collapses each entry month to one mean and computes
  t over those clusters (needs ≥6 clusters). `evaluate()` now requires **both** the
  raw OOS t and the clustered OOS t to clear the gate. A spec with 3× overlap must
  now earn its survival on independent monthly evidence.
* **OOS bootstrap CI** — `ci95` is now built from OOS trades only, and the gate
  requires its lower bound to be positive. The IS mean is still required to be
  positive, as before.
* **Honest verdicts** — `_verdict()` returns `SURVIVOR`, `fail`, or
  `n/a (no OOS)`; failures are never labelled `pass`.
* **`last_run.json`** — every real batch persists its rows; `--report` renders that
  snapshot instead of destroying the table. If the snapshot does not exist yet, it
  leaves the existing digest untouched rather than replacing real evidence with
  "queue is empty".
* **Survivor listing** — all live survivors are listed (cap 25, with an explicit
  "showing N of M" line), and each row now shows the clustered t.
* **`--reaudit`** — re-runs each recorded survivor (specs are deterministic),
  recomputes OOS stats and clustered t, writes `survivor_reaudit.md`, and annotates
  `survivors.json` with `reaudit.still_clears`. Nothing is deleted; stale survivors
  stay for the audit trail.

### `registry_measure.py`

* **Gap-aware exits.** A stop that is gapped through now fills at the open, not at
  the stop (`min(stop, open)` long / `max(stop, open)` short). A target gapped
  through fills at the open (`max(tgt, open)` long / `min(tgt, open)` short). Before
  this, every gapped stop was filled at a price the market never traded.

## Measured effect

Re-audit at 1,044 tested specs (`gate t>=4.07`):

| cohort | clears clustered gate |
|---|---|
| all recorded survivors | **7 of 28** |
| `xs_momentum` (1 trade/month) | 7 of 12 — clustered t ≈ raw t |
| `xs_momentum` (2 trades/month) | 0 of 6 — clustered t fell ~0.7–0.8 |
| `breakout` (multi-name per month) | 0 of 8 — clustered t fell by 1.5–2.6 |
| `drawdown_recovery/single_gld` | yes (t=5.11 raw, 7.85 clustered, 12 clusters) |

The single biggest casualty is `eac6f8c4b953` (`breakout/equity_us`): raw OOS
t=4.55 looked like a survivor, clustered t=1.98. `61fca928ab48` drops 4.53 → 2.98.
This is not a strategy failure — it is the cross-asset same-month correlation that
the old count ignored.

## Verification

| check | command | result |
|---|---|---|
| Compile | `py_compile` on both modules | OK |
| Unit tests | `pytest tests/test_strategy_frontier_gate.py -q` | 7 passed |
| Family enumeration | `strategy_frontier_loop.py --list-families` | 1,109 unique specs |
| Re-audit | `strategy_frontier_loop.py --reaudit` | 28 re-scored in 85 s, 7 clear |
| Digest | `--report` after a batch | 8-column table, verdict `fail`, 7 survivors |
| Live batch | `--batch 1` | tested 1, survivor 0, queue 64; `last_run.json` written |

## Remaining limitations

* `tested.jsonl` still stores stats, not trades, so a clustered t exists only for
  specs re-run by `--reaudit`. New specs record `oos_t_clustered` at test time.
* Survivors are still a **search artefact**, not an edge: they are unregistered and
  have not been forward-tested under M-107. The 7 that remain should be
  pre-registered before any claim.
* Failed specs are not written to `tested.jsonl`, so the Bonferroni `m` counts
  completed tests, not attempts. A spec that raises is retried on the next tick
  (desirable for transient data errors, but it means `m` is a lower bound).
