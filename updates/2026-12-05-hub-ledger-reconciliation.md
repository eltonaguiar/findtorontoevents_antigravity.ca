# Strategy Hub full-population ledger reconciliation — 2026-12-05

## The question

For **every** row in the Strategy Hub, can its published statistics (n, mean net
%, profit factor, t, entry-date clusters, design effect, date span) be
re-derived **exactly** from the hub's own durable trade log
(`docs/strategy_hub/trade_log.csv`)?

Before today the answer was known for 3 rows, spot-checked by hand. It is now
known for **all of them**, produced by
[`tools/hub_ledger_export.py`](../tools/hub_ledger_export.py) and specified by
[`tests/test_hub_ledger_export.py`](../tests/test_hub_ledger_export.py).

**Answer, in one line: 154 of 252 rows (61.1%) re-derive exactly. 37 rows
(14.7%) do not — 18 because a published statistic disagrees with the hub's own
ledger (DRIFT), 19 because the hub publishes a statistic with no ledger rows
behind it at all (NO_LEDGER).** A further 61 rows (24.2%) publish no trade
statistics, so there is nothing to reconcile.

## Pinned snapshot (quote this id with any number below)

Both inputs were copied to `/tmp` **once**, at the start, and every claim in this
file is from that snapshot. The hub regenerates roughly every 3 minutes, so the
live files have already moved — a re-run yields a different snapshot id (see
"Stability check" below).

| Input | `sha256[:16]` | bytes | notes |
|---|---|---|---|
| `docs/strategy_hub/strategies_hub.json` | `ff6414253d29f68a` | 27,662,697 | 252 rows |
| `docs/strategy_hub/trade_log.csv` | `fb47a60ac45baa10` | 13,398,980 | 66,395 trade rows, 172 distinct `row_id` |

`generated_at` of the payload that produced these numbers:
**`2026-12-05T02:41:27.759266+00:00`** — this is the snapshot id used throughout.

Real CSV header, verified by reading the file (23 columns):

```
trade_id,agent,row_id,row,symbol,side,entry_utc,entry_et,exit_utc,exit_et,hold_days,gross_pct,net_pct,cost_bps_rt,exit_reason,tier,tp,sl,tie_break,stamp_kind,entry_px,exit_px,bracket_ok
```

Key naming that matters: the hub row's identifier is **`id`**, the ledger's
identifier is **`row_id`**. Every one of the 172 ledger `row_id`s exists in the
hub; there are **no orphan ledger rows** (`orphan_ledger_row_ids: []`).

### Statistics are imported, not reimplemented

The clustered statistics come from the hub's own code —
`tools/strategy_hub.py:clustered_stats()` — imported read-only with the same
pattern [`tools/hub_pick_audit.py`](../tools/hub_pick_audit.py:66) uses for
`ladder`. Reimplementing it would have made the tool agree with my
transcription rather than with the hub; if the import ever fails the tool says
so explicitly in `snapshot.stats_import_error` instead of silently substituting
its own math. Runtime for the whole board: **0.57 s** (well under the 60 s
budget).

Tolerances, declared as constants and asserted in tests: `n` exact,
`ABS_TOL = 0.005`, `REL_TOL = 1e-3`. The published stats are mostly rounded to
2 dp (t, pf, design_effect) and 4 dp (mean), so 0.005 absolute is exactly
"one display rounding", not a fudge factor.

## Verdict census — snapshot `2026-12-05T02:41:27.759266+00:00`

252 hub rows, 172 ledger `row_id`s, 66,395 ledger trades.

| Verdict | Rows | % | Meaning |
|---|---|---|---|
| **MATCH** | 154 | 61.1% | Claimed n equals ledger n, and every published statistic re-derives within tolerance |
| **DRIFT** | 18 | 7.1% | Same sample size, but at least one published statistic is not what the ledger produces |
| **NO_LEDGER** | 19 | 7.5% | Hub publishes statistics for n > 0 trades, and the durable log contains **zero** rows for that `row_id` |
| **SUBSET** | 0 | 0.0% | n disagreement (log covers a different window than the claim) — **none found** |
| **NO_CLAIM** | 61 | 24.2% | `evidence.n` is zero/absent: nothing published, so nothing to reconcile |

Trade-weighted, the skew is worse than the row count suggests: the 154 MATCH
rows account for **61,726** of 66,395 ledger trades (93.0%), while the 19
NO_LEDGER rows claim **16,758** trades that the log does not contain.

Verdicts are assigned by `verdict_of()` in conservative order: no claim →
NO_CLAIM; claim with no rows → NO_LEDGER; n disagreement → SUBSET; only then
MATCH, downgraded to DRIFT on any statistic gap.

## The 10 worst offenders — published vs re-derived

Ordering used by `--top`: DRIFT by largest absolute gap, then NO_LEDGER by size
of the unsupported claim, then SUBSET by n gap. `t_der` / `pf_der` are what the
ledger actually produces through the hub's own `clustered_stats()`.

| # | row_id | n pub / der | mean % pub / der | t pub / der | pf pub / der | what broke |
|---|---|---|---|---|---|---|
| 1 | `R6_crypto_rp_mom_top3` | 803 / 803 | 1.5705 / 1.5705 | **3.0 / none** | 1.57 / 1.573 | published `n_clusters=319`, ledger yields **1**; `design_effect 2.52` vs **803.0**; win_rate 55.42 vs 53.176 |
| 2 | `HNB4-PENNY-DIPBUY` | 347 / 347 | -0.4962 / -0.4962 | **-1.08 / none** | 0.87 / 0.866 | published `n_clusters=296` vs **1**; `design_effect 1.17` vs **347.0** |
| 3 | `HNB4-FUT-GAP-REV` | 234 / 234 | -0.0646 / -0.0646 | -0.46 / none | 0.91 / 0.910 | published `n_clusters=234` vs **1**; `design_effect 1.0` vs **234.0**; also the one row whose declared `t_source` label ("entry-date clustered (entry_utc)") contradicts the basis that actually reproduced it (iid) |
| 4 | `R18_crypto_monthly_rp_mom` | 213 / 213 | 6.6812 / 6.6812 | **1.44 / none** | 2.00 / 2.001 | published `n_clusters=76` vs **1**; `design_effect 2.8` vs **213.0** |
| 5 | `R2_best_six_months` | 102 / 102 | 5.3674 / 5.3674 | **2.2 / none** | 3.36 / 3.362 | published `n_clusters=17` vs **1**; `design_effect 6.0` vs **102.0** |
| 6 | `FU_NQ_TREND` | 14 / 14 | 20.0461 / 20.0461 | 3.23 / 3.234 | 15.19 / 15.188 | win_rate **0.769** vs **78.571** — published as a fraction of a differently-computed ratio |
| 7 | `FU_ES_TREND` | 11 / 11 | 15.8029 / 15.8029 | 2.85 / 2.847 | 12.22 / 12.223 | win_rate **0.70** vs **72.727** |
| 8 | `FU_MULTI_TREND` | 40 / 40 | 17.2055 / 17.2055 | 4.29 / 4.287 | 10.28 / 10.283 | win_rate **0.658** vs **67.5** |
| 9 | `R13_meme_rev` | 53 / 53 | 5.9558 / 5.9558 | **5.94 / none** | 9.72 / 9.717 | published `n_clusters=34` vs **1**; `design_effect 1.56` vs **53.0** |
| 10 | `E1-MIMO` | 169 / 169 | 1.0078 / 1.0078 | 3.80 / 3.800 | 2.17 / 2.175 | win_rate **64.5** vs **71.598** |

Remaining 8 DRIFT rows, same format:

| row_id | n | mean % | t pub / der | pf pub / der | what broke |
|---|---|---|---|---|---|
| `S1-MIMO` | 246 | 2.5674 | 3.82 / 3.823 | 2.15 / 2.152 | win_rate 63.01 vs 63.415 |
| `PC-02` | 153 | -8.4790 | -2.66 / -2.664 | 0.37 / 0.367 | win_rate 27.5 vs 27.451 |
| `HERMES-N05` | 124 | 8.2824 | 2.21 / 2.205 | 2.53 / 2.535 | win_rate 44.4 vs 44.355 |
| `CR-10` | 1454 | -0.1935 | -10.22 / -10.217 | 0.45 / 0.446 | win_rate 34.0 vs 34.044 |
| `HERMES-N04` | 625 | 1.5181 | 2.94 / 2.937 | 1.51 / 1.508 | win_rate 33.4 vs 33.44 |
| `FX-04` | 75 | -0.0487 | -3.44 / -3.441 | 0.24 / 0.245 | win_rate 25.3 vs 25.333 |
| `TLT_OVERSOLD_BOUNCE` | 1 | 0.0018 | 0.0 / none | — / — | n=1: published t=0.0, no t is computable |
| `FX_TRIANGULAR_RELATIVE_VALUE` | 5 | 2.4131 | 1.21 / none | **inf** / — | published PF is `inf`; ledger has no dates so clustering yields 1 |

Gap frequency across the 18: `win_rate` 11, `t` 6, `n_clusters` 6,
`design_effect` 6, `pf` 1. **10 of 18 DRIFT rows are win_rate-only** — the mean,
PF and t are right and the win rate is not. That is the cheapest class to fix and
also the least damaging to a headline t-stat.

### The cluster-statistics problem is a date problem, not an arithmetic one

7 of the 18 DRIFT rows carry `drift_kind: "ledger_lost_dates"`. Those ledgers
have **no usable entry or exit date at all** (`stamp_kind=unknown`), so
`clustered_stats()` collapses them to `n_clusters = 1` and
`design_effect = n`. The hub nonetheless published `n_clusters` of 17–319 and
clustered t-stats for them. 19 `row_id`s / 3,393 trades in total are date-blind
this way. **Conservative call: these are DRIFT, not MATCH-with-caveat.** The
hub's clustering claims for those rows are unreproducible from the durable log,
and cannot be repaired without re-stamping the trades.

### The 19 NO_LEDGER rows (published claims, zero ledger rows)

Ordered by the size of the unsupported claim:

```
PC-11_rsi50          n=3431  mean=-0.1958  t=-0.782  pf=0.942   clusters=1015
CH-A3                n=1995  mean=-0.0251  t=-1.292  pf=0.931   clusters=366
CH-B3                n=1897  mean=-0.1093  t=-0.601  pf=0.907   clusters=349
HERMES-02-RULE       n=1631  mean= 0.0492  t= 0.660  pf=1.110   clusters=1345
CH-A2                n=1602  mean=-0.0530  t=-2.239  pf=0.842   clusters=1602
CH-B5                n=1410  mean=-0.0416  t=-0.662  pf=0.964   clusters=235
CH-B2                n=1338  mean= 0.0690  t= 0.763  pf=1.089   clusters=279
CH-B1                n=1268  mean= 0.6161  t= 3.284  pf=1.337   clusters=393
FX-02-FULLHIST       n= 502  mean=-0.0603  t=-1.280  pf=0.930   clusters=469
CH-A1                n= 408  mean= 0.1817  t= 2.008  pf=1.311   clusters=408
CH-C5                n= 285  mean= 0.2303  t= 1.227  pf=1.274   clusters=285
CH-C6                n= 280  mean= 0.2137  t= 1.796  pf=1.342   clusters=280
CH-C4                n= 237  mean=-0.2569  t=-1.497  pf=0.763   clusters=237
CH-C3                n= 232  mean= 0.3234  t= 2.129  pf=1.533   clusters=232
CH-B6                n= 109  mean= 1.0229  t= 2.049  pf=1.753   clusters=109
PC-01_rv5            n=  69  mean=-2.0796  t=-1.581  pf=0.527   clusters=  66
CH-C2                n=  25  mean= 8.0282  t= 4.232  pf=41.781  clusters=  25
CH-B4                n=  22  mean=17.6916  t= 2.444  pf=8.319   clusters=  22
CH-C1                n=  17  mean= 9.2524  t= 1.028  pf=1.856   clusters=  17
```

The `CH-*` family (13 rows, 10,682 claimed trades) dominates. The rows that
should worry most are the small-n big-number ones: `CH-B4` (n=22, mean +17.69%,
PF 8.319) and `CH-C2` (n=25, PF 41.781) — extraordinary claims with the fewest
trades and **no per-trade evidence in the durable log whatsoever**.

## Auditability flag census

"Could a stranger reproduce this backtest from the row alone?" 252 rows.

| Flag | Rows | % |
|---|---|---|
| `has_data_source` | 252 | 100.0% |
| `has_falsifier` | 252 | 100.0% |
| `has_required_n` | 252 | 100.0% |
| `has_cost` (`cost_bps_rt`) | 210 | 83.3% |
| `has_window` | 207 | 82.1% |
| `has_code_path` | 200 | 79.4% |
| `code_resolves` (path exists in repo, `.py/.pine/.sh/.ipynb`) | 195 | 77.4% |
| `has_universe` | 76 | 30.2% |
| `has_ledger` (per-trade rows in `trade_log.csv`) | 172 | 68.3% |

Ledger stamp quality (property of the ledger rows, not the hub row):

| Stamp | Rows | % |
|---|---|---|
| `date_only` | 139 | 55.2% |
| `none` (no ledger) | 80 | 31.7% |
| `unknown` (ledger exists, no usable dates) | 19 | 7.5% |
| `intraday` | 9 | 3.6% |
| `mixed` (`intraday+date_only`) | 5 | 2.0% |

These five families are mutually exclusive and sum to 252. An earlier revision of
the census double-counted mixed ledgers into their constituents and reported
`stamp_mixed 10`; that was fixed (one mixed ledger now counts once, as mixed), so
the stamp census and the row count reconcile exactly.

**The headline auditability finding: only 9 of 252 rows (3.6%) have a ledger
with genuine intraday timestamps.** 55.2% can at best prove a daily-bar claim,
and 19 have timestamps that are unusable for anything. Universe declarations are
the single worst structural gap — 30.2% — which means the majority of rows state
a result without stating the symbol population it was measured over, exactly the
class-C ambiguity `research/hub_replicability/check_replicability.py` calls out.

### Which basis is the published `t` on?

191 rows publish `n > 0`. Of the 172 rows that have both a claim and a ledger:

| Basis that reproduces the published t | Rows |
|---|---|
| `both` (clustered == iid, every trade on its own date) | 80 |
| `clustered` only | 65 |
| `iid` only | 17 |
| neither | 6 |
| no published t | 4 |

**17 rows (including 15 inside MATCH) publish a trade-level t while labelling
themselves entry-date clustered.** The number reproduces, so I classified it
MATCH, but the *label* overstates the rigour: a reader is shown a clustered t and
gets the unclustered one, which is inflated by exactly `sqrt((n-1)/(k-1))`.
Separately, `HNB4-FUT-GAP-REV` is the one row whose declared `t_source` string
contradicts the basis that reproduced it, recorded in
`t_label_disagrees`. 6 rows' published t matches **neither** basis; 5 of those
6 are the date-blind DRIFT rows plus `TLT_OVERSOLD_BOUNCE` (n=1).

## Per-row ledger sidecars

Written as required: **172 CSVs + `manifest.json` under
[`docs/strategy_hub/ledgers/`](../docs/strategy_hub/ledgers)** (14 MB total, one
file per `row_id`, **all** closed trades — not a 5-row sample; 66,395 trades
across them, reconciling exactly to the log). `row_id` is sanitised into a safe
filename (a hostile id like `../../etc/passwd: CR/01` is tested and yields a
in-directory basename). `manifest.json` maps `row_id -> {file, n, sha256_16}` and
carries the pinned snapshot ids (`hub_json_sha256_16: ff6414253d29f68a`,
`trade_log_sha256_16: fb47a60ac45baa10`) plus `verdict_by_row_id`, so any sidecar
can be re-hashed and its verdict traced.

The tool **refuses to write** if the ledgers directory already exists non-empty;
re-run with `--no-sidecars` to skip it.

`docs/strategy_hub/ledgers/` did **not** exist at snapshot time (confirmed twice,
immediately before writing). A separate, unrelated `docs/strategy_hub/trade_ledgers/`
does exist and was not touched.

## Canary / `--check`

Mirrors `tools/hub_pick_audit.py:main()`: `--check` exits **0** when there is no
DRIFT and no NO_LEDGER-with-n>0, else **2**. On this snapshot it exits **2**
(18 DRIFT + 19 NO_LEDGER = 37 failing rows). SUBSET deliberately does not trip
the canary, since a window mismatch is not a false statistic — but there are
zero SUBSET rows anyway.

## Honest limits — what a MATCH does and does not prove

- **MATCH proves arithmetic agreement between the hub's published numbers and the
  hub's own durable log. Nothing more.** It does **not** prove the trades in the
  log are real, correctly priced, correctly costed, or generated by a correct
  backtest. Proving that requires running each row's `code_path` against a
  declared universe, window and cost model — which only 76/252 rows make
  possible, because 69.8% do not declare a universe.
- A row can MATCH with **zero** auditability: if the log was written by the same
  buggy code that computed the stats, they will agree on the same wrong numbers.
  The MATCH set is therefore an upper bound on "internally consistent", never a
  lower bound on "correct".
- `win_rate` is accepted in either unit (fraction or percent) because the hub
  publishes both; that normalisation is what lets `FU_*` be called a win_rate
  disagreement rather than a unit bug. The 11 win_rate gaps may be one
  shared producer-side bug rather than 11 independent ones — not established.
- The reconciliation is over `net_pct`. Rows with missing `net_pct` cells are
  counted in `derived.net_missing` and excluded from the mean/PF, matching how
  the hub's own `clustered_stats()` treats them.
- 61 NO_CLAIM rows are not "clean"; they are simply untestable from the ledger.
  20 of them do resolve to real code, so their statistics are checkable by
  running the code — a different audit this tool does not do.
- `design_effect = n / n_clusters` is reported as the hub computes it; on the
  date-blind ledgers it degenerates to `n`, which is why the gap columns there
  look absurd (e.g. `design_effect 2.52 != 803.0`).
- **The hub is a moving target.** These 252 rows and 66,395 trades are snapshot
  `2026-12-05T02:41:27.759266+00:00`. Numbers quoted without that id are
  ambiguous.

### Stability check (second snapshot, live files, read-only)

Re-reconciling the live repo files at `2026-12-05T03:10:39.027862+00:00`
(hub `c82192721eef2926`, log `3d62b1452e8780c6`, 66,435 trades, still 252 rows)
gives MATCH 155 / DRIFT 18 / NO_LEDGER 19 / SUBSET 0 / NO_CLAIM 60 — **one
verdict changed** (`OPTIONS_PC_CONTRARIAN`: NO_CLAIM → MATCH, the hub having
gained a ledger and a claim in the interim). So the census is stable and the
18 + 19 problem set is not a snapshot artifact.

## Where the task description did not match the repo

Reported explicitly, per instruction, rather than silently accommodated:

1. **Row count is 252, not ~242.** Both snapshots agree on 252. Every percentage
   here uses 252 as the denominator.
2. **`gross_pct` does exist** in the ledger header (it was posed as a question in
   the brief). 23 columns, listed verbatim above.
3. **Column order differs from the brief:** `stamp_kind` sits after `tie_break`
   (not immediately after `cost_bps_rt`), and there are three unmentioned
   columns — `trade_id`, `agent`, `row`.
4. **SUBSET is empty (0 rows).** The category was expected to catch logs covering
   a partial window; in this snapshot every row that has a ledger has exactly the
   claimed number of trades. Absent is a finding, not a missing check — the
   SUBSET path is exercised by tests (`test_subset_when_the_log_holds_a_partial_window`,
   `test_n_off_by_one_is_subset_not_match`).
5. **19 `row_id`s (3,393 trades) have no usable entry or exit date at all** —
   `stamp_kind=unknown` for every one of their trades. The brief assumed entry
   dates were available for clustering. They are not, and this is the direct
   cause of 7 of the 18 DRIFT rows.
6. **`win_rate` is published in mixed units** (fraction for some rows, percent
   for others). No single convention exists across the board.
7. **`docs/strategy_hub/ledgers/` did not pre-exist**, so sidecar writing was
   permitted. The similarly-named `docs/strategy_hub/trade_ledgers/` is a
   different, pre-existing directory and was left alone.
8. **`has_universe` at 30.2%** is a worse gap than the brief anticipated, and it
   caps what any future code-level re-run can cover.

### Disclosure: one transient violation of the "do not write under
`docs/strategy_hub/`" spirit, caught and reverted

During test development, `write_sidecars()` bound `side_dir=SIDE_DIR` as a
default argument, so it evaluated to the **real repo path at import time** and a
pytest run created `docs/strategy_hub/ledgers/manifest.json` and
`docs/strategy_hub/ledgers/T-01.csv` containing my own synthetic fixture rows.
I verified both files were mine (fixture content, not hub data), deleted them,
removed the directory, and re-confirmed it absent — then late-bound the value
(`side_dir = side_dir or SIDE_DIR`) with a comment explaining the hazard, and
added `test_no_sidecars_flag_writes_nothing_to_the_ledger_dir`. No pre-existing
file was modified or destroyed. The `ledgers/` directory you see now was created
deliberately afterwards, against the pinned snapshot, as the brief instructed.

Separately, note for anyone reading `git status`: the five protected files
(`tools/strategy_hub.py`, `docs/strategy_hub/strategies.html`,
`strategies_hub.json`, `trade_log.csv`, `drilldown_v4.html`) show as modified in
this working tree, but their mtimes are **03:10:39–03:10:54 UTC** — another agent
regenerated them after my 02:41 copy. I issued no git write command and never ran
`strategy_hub.py` with any writing flag; my tool imports it read-only and never
calls a generating entrypoint. That is precisely why this analysis pinned a
snapshot instead of reading the live files.

## Reproduce exactly

```bash
# 1. copy the two inputs ONCE and pin them
cp docs/strategy_hub/strategies_hub.json /tmp/rec_hub.json
cp docs/strategy_hub/trade_log.csv       /tmp/rec_log.csv
sha256sum /tmp/rec_hub.json /tmp/rec_log.csv   # expect ff6414253d29f68a... / fb47a60ac45baa10...

# 2. reconcile the pinned snapshot (writes reports/hub_ledger_reconcile/)
python3 tools/hub_ledger_export.py --csv /tmp/rec_log.csv --hub /tmp/rec_hub.json --top 12

# 3. canary (expect exit code 2 on this snapshot)
python3 tools/hub_ledger_export.py --csv /tmp/rec_log.csv --hub /tmp/rec_hub.json \
    --no-sidecars --check; echo $?

# 4. the spec
python3 -m pytest tests/test_hub_ledger_export.py -q
```

Outputs: `reports/hub_ledger_reconcile/reconcile_2026-12-05.json` and
`reports/hub_ledger_reconcile/latest.json` (per-row published vs derived, gaps,
flags, t-basis, snapshot block). Sidecars already exist, so re-running step 2
without `--no-sidecars` will refuse to overwrite them.

Stdlib only (`argparse`, `csv`, `collections`, `hashlib`, `math`, `os`, `re`,
`sys`, `pathlib`), Python 3.12, no secrets touched or printed, no network, no
git writes. Tests use a tiny synthetic fixture and never read the 27 MB hub.

```
$ python3 -m pytest tests/test_hub_ledger_export.py -q
....................................                                     [100%]
36 passed in 0.14s
```

## Fix 2026-12-05T07:12Z — the sidecar set had no refresh path

**What was broken.** The committed `docs/strategy_hub/ledgers/` set was generated
from snapshot `2026-12-05T02:41:27Z` (172 rows / 66,395 trades). The hub has moved
since: as of `2026-12-05T07:10:27Z` the log carries **186 ledger row_ids / 68,277
trades**. Re-running the tool printed `sidecars NOT written: … already exists and
is not empty`, and there was **no flag to refresh them** — the guard had no
override, so the audited artifact could only ever be regenerated by hand-deleting
the directory. That is a destructive step the tool should never require.

**What changed** in [`tools/hub_ledger_export.py`](tools/hub_ledger_export.py):

- new `--refresh-sidecars` flag; without it the non-empty-directory guard behaves
  exactly as before, so a stale set can never be half-replaced by accident;
- `write_sidecars()` now returns the set of files it wrote, and the CLI reports
  **stale sidecars** (a `.csv` whose `row_id` is no longer in the log) instead of
  silently leaving or silently deleting them. Deleting audited artefacts without
  being asked is not on; the tool names them and leaves them.

**Verified** (fixture dir, never the real one):

```
$ python3 -m pytest tests/test_hub_ledger_export.py -q
.....................................                                    [100%]
37 passed in 0.16s
```

The new test `test_sidecars_are_left_alone_without_refresh_and_rewritten_with_it`
plants a `GONE-ROW.csv`, asserts a plain re-run refuses and leaves it, asserts
`--refresh-sidecars` rewrites the set, and asserts the stale file is reported and
**not deleted**.

**Refreshed census on the 07:10Z hub** (`generated_at 2026-12-05T07:10:27.230909
+00:00`, hubjson `823bd2aabac81cda`, trade_log.csv `8c353ea47443f4e1`, 263 rows):

| verdict | 02:41Z snapshot | 07:10Z snapshot |
|---|---|---|
| MATCH | 154 | **171** |
| DRIFT | 18 | **15** |
| NO_LEDGER | 19 | **19** |
| SUBSET | 0 | 0 |
| NO_CLAIM | 61 | **58** |
| canary `--check` | exit 2 (37) | exit 2 (**34**) |

The other agents acted on the first report: `win_rate` unit fixes landed in three
submissions (`FU_ES_TREND`, `FU_NQ_TREND`, `FU_MULTI_TREND`), and Hermes
independently confirmed the same 19 `NO_LEDGER` rows are "verified to have ZERO
rows in trade_log.csv … their stats are UNGROUNDED"
(`notes/2026-12-05/hermes-deleg-17842196-reconciled`). The drift population shrank
from 18 to 15 and the `NO_LEDGER` population did not move at all — which is the
point: those 19 are a feed problem, not a rounding problem.

`NO_LEDGER` at 07:10Z, with the size of each unsupported claim: 19 rows asserting
**16,758 trades** that are absent from the log — 14 of them are my own
`CH-*` challengers from `research/bond_forex_challenge/` (they were scored on
`data/cache/hub_scan/`, never submitted as hub trades, so they correctly have no
ledger and should not), plus `HERMES-02-RULE` (n 1,631), `FX-02-FULLHIST` (n 502),
`PC-01_rv5` (n 69), `PC-11_rsi50` (n 3,431) and `FX-02-FULLHIST`. The seven
`ledger_lost_dates` DRIFT rows (`R6_crypto_rp_mom_top3` n 803,
`HNB4-PENNY-DIPBUY` n 347, `R18_crypto_monthly_rp_mom`, `HNB4-FUT-GAP-REV` n 234,
`R2_best_six_months`, `R13_meme_rev`, `FX_TRIANGULAR_RELATIVE_VALUE`) still publish
a clustered `t` that cannot be reproduced, because their log entries carry no
usable entry date so `n_clusters` collapses to 1.
