# The other survivor lists: 16 of 25 TA-sweep survivors were overlap artefacts

**Date:** 2026-12-07
**Tool:** `tools/audit_survivor_overlap.py` (new)
**Tests:** `tests/test_audit_survivor_overlap.py` (6 passing)
**Report:** `reports/survivor_overlap_audit_2026-12-07.md` + `.json`

## What was asked

After the frontier gate was corrected to count entry-month clusters instead of raw
trades, audit the **other** survivor lists in the repo for the same overlap-inflated
t-stat.

## Why this needed a tool, not an opinion

A survivor list can only be re-scored if it stores the trades. `tested.jsonl` in
`reports/frontier/` stores stats, which is why that list needed a full re-run
(`--reaudit`). Elsewhere the situation is mixed: one artifact has every trade, another
has 68k rows, and several have only a headline `t`. So the audit reports per artifact
whether it was actually re-scored, and labels summary-only lists **UNVERIFIABLE** rather
than assuming they are clean. An unverifiable list is not a passing list.

`tools/audit_survivor_overlap.py` uses an explicit path table (`ARTIFACTS`) — no globs,
no worktree copies — and computes for each row:

* raw t over trades, recomputed from the rows (so a stored `t` cannot be trusted blindly);
* clustered t over **entry-month** means (the frontier rule: `_cluster_means` + t over
  clusters, ≥6 clusters required);
* design effect `(t_raw / t_clustered)²` — how much of the raw t was replication;
* a verdict: `DIES_ON_CLUSTERING`, `SURVIVES_BOTH`, `BELOW_BAR_BOTH`, or `UNVERIFIABLE`.

It writes the report and JSON; it never mutates the artifacts it audits.

## Findings

### 1. TA candle sweep — 16 of 25 survivors do not clear their own bar when clustered

`reports/ta_sweep/results.json` stores every trade, so this is a real re-score, using
the sweep's own bar (`IS t≥2`, `OOS t≥2`, `OOS n≥20`, pooled `n≥40`) with both t legs
clustered.

| survivors audited | still clear the clustered bar | die on clustering |
|---|---|---|
| 25 | **9** | **16** |

The worst collapses are not marginal:

| rule | class | stored t | pooled t (clustered) | OOS t (clustered) | design effect |
|---|---|---|---|---|---|
| `keltner_up_h10` | ETF | 5.03 | 0.68 | 0.39 | ~1.9×10³ |
| `keltner_up_h10` | EQUITY | 5.39 | 1.86 | 0.68 | large |
| `range_break_h10` | EQUITY | 4.99 | 3.55 | 0.81 | moderate |
| `bb_break_up_h10` | EQUITY | 4.23 | 2.60 | 0.94 | moderate |
| `donchian20_h10` | EQUITY | 5.78 | 3.02 | 1.11 | moderate |

(`t` in that file is pooled across IS+OOS, so it is compared against the pooled
clustered figure; the `clears` column applies the sweep's IS/OOS bar.)

`momentum_12_1`, `rsi2` (both thresholds) and `macd_cross` survive on clusters —
they are the ones whose evidence does not depend on overlapping entries.

### 2. Strategy challenge 2026-12-05 — 8 strategies drop below t=2

`.bench_scratch/challenge_20261205/data/all_trades.json` has 68,281 rows across 186
strategies.

| strategies | die on clustering | survive both |
|---|---|---|
| 186 | **8** | 43 |

| strategy | n | raw t | clustered t | clusters | design effect |
|---|---|---|---|---|---|
| `ET-06` | 405 | 7.73 | **−1.41** | 274 | 30.2 |
| `EQ-03` | 211 | 3.14 | 1.18 | 50 | 7.1 |
| `OPTIONS_VXX_CONTANGO_TREND` | 136 | 2.11 | 0.93 | 81 | 5.1 |
| `CR-09` | 147 | 2.53 | 1.12 | 57 | 5.1 |
| `HERMES-08` | 15 | 2.69 | 0.73 | 7 | 13.6 |
| `CR-05` | 488 | 2.64 | 1.85 | 70 | 2.0 |
| `CR_BTC_DOMINANCE_ROTATION` | 335 | 2.19 | 1.56 | 105 | 2.0 |
| `HERMES-ETF-MOM63-T3` | 297 | 2.47 | 1.72 | 99 | 2.1 |

`ET-06` is the clearest case: raw t=7.73 becomes **−1.41** once months are the unit,
which means its apparent edge was almost entirely same-month replication, not a
consistent monthly effect. It should not be cited as a finding.

### 3. Hermes edge lab — already overlap-aware, and it holds

`research/hermes_edge_lab/lab_final_stats.json` reports both `t_iid` and
`t_clustered`. All 6 rows keep their sign and none falls below t=2 (design effects
1.0–1.14). This is the one list that did not need correcting.

### 4. Strategy hub submissions — 148 records carry a `t`, 21 have no per-trade ledger

`docs/strategy_hub/submissions/*.json` has 148 strategy records with `evidence.t`.
**21 of them have no per-trade ledger**, so their t cannot be clustered or re-checked
at all; 4 of those carry a status (`CANDIDATE`/`FORWARD`/`PROVEN`) a reader could
mistake for evidence. Under the hub's own v1.1 rule a row with `n > 0` and no ledger is
`REGISTERED — NOT TRACKABLE`, so this is a gap in the submissions, not a defect in the
hub renderer.

### 5. `stabilization/validated_winners.json` — 10 winners, zero stored trades

The p-value there is a **binomial over trade count**, which carries the same
independence assumption as a raw t. With no stored rows it cannot be re-scored, so the
10 winners (e.g. `connors_rsi2`, n=895) remain unverified under the clustered rule.
Nothing was changed in that file; treating it as clean would be the error.

## Verification

| check | command | result |
|---|---|---|
| Compile | `py_compile tools/audit_survivor_overlap.py` | OK |
| Unit tests | `pytest tests/test_audit_survivor_overlap.py -q` | 6 passed |
| Full audit run | `python3 tools/audit_survivor_overlap.py` | 5 artifacts, 0 parse errors |
| Independent cross-check | recomputed `keltner_up_h10`/ETF clustered t by hand (stdlib only) | 0.39 — matches the tool |

## Limitations

* Entry-month clustering is coarse for intraday rules; a strategy that trades many
  times inside one month is collapsed to a single observation, which can *understate*
  t as easily as the raw count overstated it. The verdicts above are only as good as
  the month unit.
* Several lists (hub submissions, `validated_winners.json`) cannot be audited at all
  until they store per-trade rows. They should not be described as survivors in the
  meantime.
* No artifact was modified. Nothing here is a verdict on tradeability: a clustered
  pass is still a search artefact until forward-tested under M-107.
