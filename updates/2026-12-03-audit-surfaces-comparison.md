# Audit surfaces comparison - /audit vs /audit2 vs /audit3 - 2026-12-03

Scope: the three public audit surfaces at `findtorontoevents.ca/audit`, `/audit2` and `/audit3`, compared
for consistency evidence relevant to "most consistent over time set of symbols and/or strategies".
Prior context read: `updates/2026-12-03-extensive-scan-synthesis.md` (no asset class has a proven edge)
and `updates/2026-12-03-db-consistency-scan.md` (80/347 strategy-symbol pairs are constant-PnL templates).

Protocol: read-only. No server was started, no scanner/trainer/bot was run, no order was placed, no
existing file was modified. Live pages and their JSON were fetched with `curl --max-time 15`; repo copies
were read from disk. Every number below is quoted from a fetched file or a repo file.

---

## Surfaces located

| Surface | HTML (repo) | Generator | Data files | Repo data mtime | Live data generated_at | Metrics displayed |
|---|---|---|---|---|---|---|
| `/audit/` | [`audit_dashboard/index.html`](../audit_dashboard/index.html) (1,439,211 B) | `.github/workflows/audit-dashboard.yml` (cron `10 */3 * * *`) -> `audit_trail/dashboard_generator.py` | [`audit_dashboard/data/dashboard_data.json`](../audit_dashboard/data/dashboard_data.json) (25.8 MB), plus `strong_signals.json`, `money_ready_verdict.json`, `denominator.json`, `strategy_tribunal_latest.json`, `theory_tracker.json`, `stock_prices.json` | 2026-11-22 04:00Z | **2026-12-03T16:02:55Z** (28.6 MB) | WR, PF, expectancy, PnL (rolling-100 compounded EW headline, plus raw additive), per-class tiles, intrabar-true tiles, portfolios, leaderboard (1,032 rows), backtest-vs-forward decay, asset-class health, conflicts/consensus |
| `/audit2/` | [`audit_dashboard/audit2.html`](../audit_dashboard/audit2.html) + [`audit2.js`](../audit_dashboard/audit2.js) | same `audit-dashboard.yml` build (page deployed with `/audit`); forward rows from `reports/forward_observations.jsonl` | [`audit2_forward.json`](../audit_dashboard/data/audit2_forward.json), [`audit2_pods.json`](../audit_dashboard/data/audit2_pods.json), and **`audit3_ledger.json`** (verdicts are read from audit3, not computed here) | 2026-11-19 21:00Z (pods) | **2026-12-03T12:45:44Z** | Per-class verdict table (from audit3), pod registry (7-12 pods: pre_registered / observe / post_hoc / declined), forward evidence clock (rows per hypothesis, benchmark-leg coverage, intrabar-resolved flag, gate reasons), trial budget, cost-gate note, measures library, traps/graveyard |
| `/audit3/` | [`audit_dashboard/audit3.html`](../audit_dashboard/audit3.html) | `.github/workflows/audit3-ledger.yml` (cron `23 */6 * * *`) -> `alpha_engine/audit3_tribunal.py` (generator_version `audit3.v2`) | [`audit3_ledger.json`](../audit_dashboard/data/audit3_ledger.json) (592 KB), `audit3_evidence.json` (2.5 MB), `audit3_verdict_history.json`, `forward_book.json`, `reports/audit3_confirmatory.json` | 2026-11-20 01:57Z | **2026-12-03T12:45:45Z** (source snapshot 10:05:16Z) | Verdict per strategy cell / symbol / section / source family / class: PROVEN_T2, CANDIDATE, WEAK, KILL, INSUFFICIENT_N. Net expectancy per trade (gross and net of measured slippage), net 95% CI, 2x-cost CI, PF, WR, p-value, BH q, DSR (with n_trials), materiality floor, MDE, selection alpha, kill tribunal, persistence |

Generators confirmed by code:
- audit3: `provenance.module = alpha_engine/audit3_tribunal.py`, `generator_version audit3.v2`, `git_sha f32c75b60111`.
- audit2: [`audit2.js`](../audit_dashboard/audit2.js) loads `audit2_forward.json`, `audit2_pods.json` and `audit3_ledger.json`; its own header says "Live verdicts come from audit3_ledger.json".
- audit: [`index.html`](../audit_dashboard/index.html) fetches `data/dashboard_data.json` and the sidecar JSONs listed above.

---

## Live vs repo accessibility

**Live pages were REACHABLE** (all HTTP 200, fetched 2026-12-03T16:43Z):

| URL | HTTP | bytes | time |
|---|---|---|---|
| https://findtorontoevents.ca/audit/ | 200 | 1,441,635 | 0.22 s |
| https://findtorontoevents.ca/audit2/ | 200 | 7,229 | 0.06 s |
| https://findtorontoevents.ca/audit3/ | 200 | 48,299 | 0.17 s |
| https://findtorontoevents.ca/audit3/audit3_ledger.json | 200 | 726,474 | - |
| https://findtorontoevents.ca/audit2/audit2_forward.json | 200 | 6,983 | - |
| https://findtorontoevents.ca/audit2/audit2_pods.json | 200 | 7,231 | - |
| https://findtorontoevents.ca/audit/data/dashboard_data.json | 200 | 28,643,466 | - |
| https://findtorontoevents.ca/audit/dashboard_data.json | 404 | 992 | - |

**The repo copies are stale** - every surface differs from live, by hash and by timestamp:

| Surface | Repo HTML | Live HTML | Repo data | Live data | Staleness |
|---|---|---|---|---|---|
| /audit | sha a225c01e... | sha fe904e0b... | 2026-11-22 04:00Z | 2026-12-03T16:02Z | data ~11.5 days old in repo |
| /audit2 | sha 97ead828... | sha 77307ac0... | 2026-11-19 21:00Z | 2026-12-03T12:45Z | data ~14 days old in repo |
| /audit3 | sha fe0d53be... | sha 5dc3e11b... | 2026-11-20 01:57Z | 2026-12-03T12:45Z | data ~13.5 days old in repo |

All headline numbers in this report use the **live** payloads; repo-vs-live deltas are noted where they
matter. The live HTML for /audit2 and /audit3 is also smaller than the repo HTML (7.2 KB vs 9.2 KB; 48.3 KB
vs 45.9 KB), so the deployment is not a byte-for-byte copy of this checkout.

---

## Comparison table

Population and scope per surface:

| Question | /audit | /audit2 | /audit3 |
|---|---|---|---|
| Population shown | All closed picks after the dashboard's own integrity filter: `total_closed_picks 17,350`, `valid_closed_picks 8,937`, `total_resolved 9,515` (headline denominator), `integrity_excluded 7,704`, `closed_excluded_from_headline 7,835` | **No pick populations of its own.** Shows the audit3 verdicts, the pod registry and per-hypothesis forward rows (`n_rows 470`) | Canonical view: `total_closed_picks 15,634`, `valid_closed_picks/scored_rows 9,428` (60.3%), `unscored 6,206`, `zero_pnl 164` |
| Excludes | Ghost rows, mirror duplicates (131), sign-contradictions, auto-expired, invalid rows | - | `invalid_row 6,015`, `mirror_duplicate 130`, `non_performance_exit 43`, `resolver_breakeven_fallback 18`; auto-expired 10,857 dropped; integrity-excluded 6,076 removed before export |
| Asset classes | All 8 (CRYPTO, EQUITY, FOREX, ETF, BOND, FUTURES, COMMODITY, SPORTS) | All classes as verdict rows (inherited from audit3), plus pod classes | 7 (CRYPTO, EQUITY, ETF, FOREX, COMMODITY, BOND, FUTURES) |
| Metrics | WR, PF, expectancy, PnL, avg win/loss, per-system and per-class tiles | Verdict, n, net expectancy, net 95% CI, 2x-cost OK, DSR, required_n (from audit3) + pod gate status | Net expectancy, 95% CI (1x and 2x), PF, WR, p, BH q, DSR, MDE, materiality floor, selection alpha, verdict, persistence |
| Costing | Gross ledger PnL in `by_asset_class.pnl` (slippage is a separate section) | Inherited from audit3 (costed) | **Costed**: measured per-class round-trip slippage, plus a 2x stress gate |
| Date range / window | Rolling: `daily_pnl_days 288`; all-time closed ledger | Forward rows dated after pod registration (2026-11-19) | Canonical closed ledger (all-time), source snapshot 2026-12-03T10:05Z |
| n behind headline | CRYPTO 5,477 closed; EQUITY 34; FOREX 177; ETF 15; BOND 7; FUTURES 6; COMMODITY 22 | 470 forward rows total; H-119 n=435, others 1-16 | CRYPTO 7,423; EQUITY 969; ETF 599; FOREX 319; COMMODITY 69; BOND 43; FUTURES 6; 369 cells (68 tested) |

Headline per-class numbers (live payloads):

| Class | /audit n | /audit WR | /audit PF | /audit PnL | /audit3 n | /audit3 WR | /audit3 PF | /audit3 net exp | /audit3 verdict |
|---|---|---|---|---|---|---|---|---|---|
| CRYPTO | 5,477 | 40.6% | 0.96 | -337.57 | 7,423 | 40.4% | 0.850 | -0.286% | 0 proven / 0 candidate (all cells) |
| EQUITY | 34 | 52.9% | 0.38 | -56.26 | 969 | 44.9% | 1.037 | +0.079% | none proven |
| ETF | 15 | 20.0% | 0.43 | -13.65 | 599 | 43.6% | 1.011 | +0.013% | none proven |
| FOREX | 177 | 12.4% | 0.26 | -70.48 | 319 | 28.5% | 0.483 | -0.194% | none proven |
| COMMODITY | 22 | 36.4% | 20.16 | +22.31 | 69 | 30.4% | 0.640 | -0.362% | none proven |
| BOND | 7 | 42.9% | 0.54 | -3.14 | 43 | 37.2% | 0.626 | -0.209% | none proven |
| FUTURES | 6 | 16.7% | 0.16 | -21.59 | 6 | 16.7% | 0.150 | -3.698% | none proven |

audit3 summary (live): `n_rows 9,428`, `n_cells_total 369`, `n_cells_tested 68`, `n_proven 0`,
`n_candidate 0`, `n_weak 62`, `n_kill 6`, `n_insufficient 301`, `kill_rate_pct 8.82`,
`n_proven_symbols 0`, `n_proven_classes 0`, `n_confirmatory_cells 0`, `n_discovery_cells 369`.
Selection alpha overall: n=3,075, `pick_net_pct -0.2307`, `hold_net_pct -0.0314`, `alpha_pct -0.1993`,
CI [-0.4188, +0.0235] - i.e. picks underperform direction-adjusted buy-and-hold.

Audit headline PnL (live): `rolling_100_compounded_ew -1.12`, `raw_additive_sum -1,581.65`,
`full_ledger_compounded_ew -99.0`, `annualized_geomean -99.9`.

---

## Disagreements

Same asset class on /audit vs /audit3, relative difference (all >10% flagged):

| Class | n diff | WR diff | PF diff | Note |
|---|---|---|---|---|
| CRYPTO | **-26.2%** | +0.5% | **+13.0%** | same WR, different PF from different populations |
| EQUITY | **-96.5%** | **+17.8%** | **-63.4%** | /audit n=34 vs /audit3 n=969 |
| ETF | **-97.5%** | **-54.1%** | **-57.5%** | /audit n=15 vs /audit3 n=599 |
| FOREX | **-44.5%** | **-56.5%** | **-46.1%** | /audit WR 12.4% vs /audit3 28.5% |
| COMMODITY | **-68.1%** | **+19.6%** | **+3,048.5%** | /audit PF 20.16 vs /audit3 0.640 |
| BOND | **-83.7%** | **+15.3%** | **-13.7%** | /audit n=7 vs /audit3 n=43 |
| FUTURES | 0.0% | +0.2% | +7.0% | only class that agrees (n=6 both) |

**Top 3 disagreements:**
1. **ETF**: /audit 20.0% WR / PF 0.43 on n=15 vs /audit3 43.6% WR / PF 1.011 on n=599 - the /audit tile is a 15-pick sample; /audit3 scores 40x more rows of the same asset class.
2. **COMMODITY**: /audit PF **20.16** (n=22) vs /audit3 PF **0.640** (n=69, net -0.362%/trade). The /audit number is the exact no-loss-denominator artifact the extensive scan warns about ("stop quoting profit factors from no-loss denominators"); /audit3 is net of 0.15% round-trip slippage.
3. **FOREX**: /audit 12.4% WR / PF 0.26 (n=177) vs /audit3 28.5% WR / PF 0.483 (n=319) - a 56.5% relative WR gap; both agree the class is net-negative, they disagree on how badly.

Also material: **EQUITY** - /audit PF 0.38 vs /audit3 PF 1.037 (sign flip on profitability) because /audit has 34 closed equity rows against audit3's 969. **CRYPTO** - the largest population on both surfaces and the only class where both agree on WR (40.6% vs 40.4%), but PF differs 13% (0.96 vs 0.85) because audit3 subtracts costs.

audit2 is not an independent measurement: its verdict table is rendered from `audit3_ledger.json`, so it
agrees with /audit3 by construction. Its only independent numbers are the forward evidence rows:
H-119 n=435, net PF 1.135, PF CI-LB 0.9325, IR 0.0502, benchmark coverage 80%, `gate_ready false`
(reasons: "net PF CI-LB 0.9325 <= 1.0 and IR 0.05 < 0.5", "benchmark_leg_ret coverage 80% < 90%"); every
other hypothesis is n<=16. Pod statuses: 0 pre_registered, 7 observe, 1 post_hoc, 3 declined
(POD-EQUITY-BREAKOUT, POD-CRYPTO-ENSEMBLE-GRADE, POD-CRYPTO-RSI5070-US).

Repo-vs-live staleness disagreements (repo data vs live data, same surface): audit3 `n_rows 8,769 -> 9,428`,
`n_kill 8 -> 6`, `n_confirmatory_cells 8 -> 0`, `valid_closed_picks 7,942 -> 9,428`; audit
`total_closed_picks` and `excluded_closed 6,087 -> 7,835`. The repo copies would give different answers than
the live pages for the same question - do not cite the repo JSON as current.

---

## Most-conservative surface

**/audit3 is the most conservative.** It applies, in order: the canonical-row denominator (drops 6,015
invalid rows, 130 mirror duplicates, 43 non-performance exits, 18 resolver fallbacks, 10,857 auto-expired
and 6,076 integrity-excluded), measured per-class slippage, a 2x-cost stress CI, bootstrap CI on net
expectancy, Benjamini-Hochberg multiplicity, DSR over the full 369-cell search space, a symbol-share cap
(60%), a source-share cap (90%), a persistence requirement across 2 runs, and a selection-alpha gate. It
promotes nothing: 0 proven, 0 candidate, and 2 classes (CRYPTO, FOREX) have a net-expectancy CI entirely
below zero. Its verdicts on the biggest symbols are KILL/WEAK (BTC LONG n=402 KILL, ETH LONG n=449 WEAK).

**/audit is the most optimistic** for single-class numbers, for three reasons visible in the payload:
- it mixes open/unrealized state into tiles (`active` counts appear alongside closed), and its PnL is a
  gross ledger sum with a bounded rolling-100 headline that is 99 points better than the full-ledger
  compounded view (-1.12 vs -99.0);
- it computes WR/PF on wins+losses+flat only and excludes 7,835 closed rows from the headline;
- its per-class samples are tiny (ETF 15, BOND 7, FUTURES 6, EQUITY 34) so a handful of rows drive the PF
  (COMMODITY PF 20.16 on 22 picks).
Its truth-layer banner itself says RAW is net-unprofitable and no asset class passes real-money thresholds,
so the surface is honest at the top but its per-class tiles are the least filtered.

**/audit2 sits between them by design**: it is the "candidate & methodology library" - forward-only
evidence, costed and benchmark-gated, but almost no pod has enough rows (only H-119 has n>=100, and it
fails its gate).

---

## Verdict

| Surface | Verdict | Reason |
|---|---|---|
| `/audit/` | **PARTIALLY_USABLE** | Good for a wide, all-class inventory and for spotting artifacts (it flags them itself), but its per-class numbers are gross, small-n and not deduped the way audit3 is. Useful as a cross-check of *which* classes exist and roughly how they behave; not usable as consistency evidence per strategy or symbol. |
| `/audit2/` | **PARTIALLY_USABLE** | It is the only surface that states, per hypothesis, how much forward evidence exists and whether the benchmark leg is covered. Today only H-119 has n>=100 and it fails its gate (PF CI-LB 0.9325, IR 0.05, coverage 80%); everything else is n<=16. Usable as an evidence clock, not as a result. Its verdicts are audit3's, so it adds no independent consistency measurement. |
| `/audit3/` | **USABLE** | The only surface that scores every closed row on a canonical denominator with costs, multiplicity and persistence, and the only one that reports per-strategy, per-symbol and per-class verdicts with n and CIs. Its answer to "most consistent over time" is currently: **nothing is consistent** - 0 proven, 0 candidate, 0 confirmatory, 0 proven symbols/classes; the durable symbols (BTC LONG, XRP LONG, ETH LONG) are KILL/WEAK, and only BTC SHORT (n=263, PF 1.042, +0.024%/trade) is even weakly positive among the top-n symbols. It is usable because it is conservative and explicit, not because it finds an edge. |

Note of agreement with prior context: the extensive-scan synthesis concluded "no asset class has a proven
edge". All three surfaces, read at their most conservative, agree - audit3 finds 0 proven, /audit's banner
says no class passes real-money thresholds, and /audit2's forward clock has no gate-ready pod. The
disagreement is in the *magnitude* of the per-class tiles (/audit optimistic, /audit3 costed), not in the
bottom line.

---

## Recommended single source of truth

**Use `/audit3` (`audit3_ledger.json`, generated by `alpha_engine/audit3_tribunal.py`) as the single source
of truth for consistency questions about strategies and symbols**, and use `/audit2` only for the forward
evidence clock (how many post-registration rows each hypothesis has and whether its benchmark leg is
covered). Use `/audit` for inventory and context, never for a per-class edge claim.

Reasons: audit3 is the only surface with (a) a documented canonical denominator, (b) measured and stressed
costs, (c) multiplicity control over the full search space, (d) per-strategy and per-symbol verdicts with
n and CIs, and (e) persistence across runs. It cannot be gamed by a small-n PF (its FUTURES n=6 row is
INSUFFICIENT_N rather than a headline), and it is the surface the other two already read from.

Caveat for the user: because audit3 is the conservative one, "most consistent over time set of symbols
and/or strategies" currently has a null answer - no symbol and no strategy is proven across time. The
closest candidates to monitor (all WEAK, not proven) are BTC SHORT (n=263, PF 1.04) and NEAR LONG
(n=252, PF 1.22); the strongest negative evidence is BTC LONG (n=402, KILL, PF 0.52) and XRP LONG
(n=349, KILL, PF 0.69).

---

## Addendum 2026-12-03 - per-strategy PoC and backtest status

This addendum answers the follow-up "elaborate and create a proof of concept of each strategy, and
backtest them if not already". Read-only, no server, no scanner, no orders; no existing file modified.
Inputs: the live canonical rows (`/audit/data/resolved_closed_picks_net.json`, 4.1 MB, 9,515 rows,
generated 2026-12-03T16:06Z), the live `audit3_ledger.json`, the live `dashboard_data.json`
(`picks.recent_closed`, 3,500 rows with TP/SL), the repo's `backtest_vs_forward` / `leaderboard`
tables, and the cached OHLCV bars in `paper_trading/live_sim/bars/` and
`paper_trading/ml_live_portfolio/bars/`. All scripts were inline and deterministic (seeded); nothing
was written outside the report.

### Existing backtest coverage

- `dashboard_data.json` has 254 `backtest_vs_forward` rows (254 distinct strategies), but only **29**
  carry any backtest trades. Of those 29, the verdicts are 8 `SURVIVOR`, 10 `PROMISING`,
  7 `MARGINAL`, 3 `ELIMINATED`, 1 `INSUFFICIENT`; the other 225 `backtest_vs_forward` rows have no
  verdict. Example: `connors_rsi2` bt_wr 68.7 / 923 trades / Sharpe 1.75 / SURVIVOR, but forward WR
  12.5% on 9 trades - a 56-point decay.
- audit3 has 39 strategies with n>=30 in the ledger. **25 already have a backtest row; 14 do not**:
  `Bollinger MR`, `Breakout Momentum`, `Classic Momentum`, `MomentumEMA`, `crypto_signal_engine`,
  `crypto_winners`, `extreme_fear`, `forex_zscore_200d_fade`, `luxalgo_confluence`,
  `momentum_breakout`, `stochrsi_macd_combo`, `strong consensus (alpha_engine, luxalgo_filters)`,
  `top_gainers_momentum`, `unknown`.
- No new historical backtest was run for the 25 covered strategies (already covered). For the 14
  uncovered strategies the "proof of concept" is PoC leg 1 below: their realized per-pick rows are
  re-derived with a bootstrap CI, a sign-flip null and a market-window baseline. A full signal-level
  backtest of the 14 needs bars for their symbols and the strategy's entry rule, which is not
  available from the ledger rows alone - so the PoC scores what is testable and says so.

### PoC leg 1 - per-strategy re-derivation on the canonical rows (67 cells, n>=20)

For every (asset_class, strategy, direction) cell with n>=20 on the live canonical rows: mean net
PnL, WR, PF, seeded 2,000-resample bootstrap 95% CI, 1,000-draw sign-flip null p-value, chronological
split-half, and a market-window baseline (alpha = cell mean minus the mean net of all rows closed at
the same timestamps).

- **58 of 67 cells agree with audit3 on the sign of both CI ends**; 9 differ. The audit3 verdict
  distribution is reproduced in kind: no cell reaches PROVEN_T2 or CANDIDATE, 62 are WEAK, 6 KILL.
- Cells with the most negative evidence (bootstrap upper bound < 0, i.e. proven harm in the PoC):
  `luxalgo_confluence` CRYPTO LONG (n=2,261, mean -0.174%, CI [-0.301, -0.039], null p=0.995),
  `extreme_fear` CRYPTO LONG (n=486, -0.968%, CI [-1.488, -0.418], p=1.000),
  `unknown` CRYPTO LONG (n=263, -0.960%, CI [-1.598, -0.286], p=0.999),
  `stochrsi_macd_combo` CRYPTO LONG (n=154, -0.681%, CI [-1.158, -0.198], p=0.998).
- Best cells, all still unproven: `momentum_breakout` CRYPTO LONG (n=129, +0.628%, CI crosses 0),
  `rs-breakout-scout` ETF LONG (n=82, +0.635%, p=0.052 - the only cell near conventional
  significance), `crypto_rsi_whaleconfirmed_v1` CRYPTO SHORT (n=105, +0.112%, p=0.134).
- **One real cross-file inconsistency:** `stochrsi_macd_combo` CRYPTO LONG is n=155 in the canonical
  rows (111 `alpha_engine` + 44 `rapid_fire`) but n=44 in audit3 with `single_source=true`. audit3
  scores a subset of the rows the canonical file publishes for that cell. The same check is worth
  running for every cell with `single_source=true`.
- The market-window baseline moves little: most cells' alpha vs same-window peers is within +-0.1%,
  so the negative means are not merely market beta. The clearest exceptions are `unknown` LONG
  (-0.33% alpha) and `luxalgo_confluence` LONG (-0.06%) on the downside, and `luxalgo_confluence`
  SHORT (+0.08%) on the upside.

### PoC leg 2 - intrabar-true replay (311 picks with cached bars)

For picks whose entry..close window is fully covered by cached 5m/1h bars, TP/SL was replayed
bar-by-bar with first-touch and SL wins ties, then compared with the ledger outcome.

| measure | value |
|---|---|
| picks replayed | 311 (BTCUSDT 86, ETHUSDT 118, SOLUSDT 66, SPY 11, XRPUSDT 7, QQQ 5, AAPL 18) |
| ledger outcome == intrabar outcome | 225 (72.3%) |
| disagree | 86 (27.6%) |
| **ledger says TP but SL was touched first** | **22** |
| ledger says SL but TP was touched first | 10 |
| ledger says TP/SL but neither was touched (time exit) | 54 |
| ledger total PnL on these picks | -48.99% |
| intrabar-replayed total PnL | -1.65% |
| mean per pick, ledger / intrabar | -0.158% / -0.005% |

Reading: on this sample the ledger is **not** systematically optimistic - the intrabar replay comes
out 47 points better in total, largely because many ledger losses are time-based closes that the
replay would have exited at a smaller loss. But 22 picks were booked as winners when price hit the
stop first, which is the optimistically-biased error, and it concentrates in a few strategies:
`drawdown_recovery_rsi_eth` (n=11, intrabar 8.79 points worse than ledger),
`drawdown_recovery_rsi_sol` (n=9, -5.93), `stoch-rsi-scout` (n=5, -5.17),
`strong consensus (kol_consensus, luxalgo_filters)` (n=3, -3.33). Those are the strategies whose
ledger numbers should be distrusted most. The sample is spot-check-sized (311), not a full
re-resolution.

### PoC leg 3 - forward evidence (audit2)

No strategy has forward evidence yet: only H-119 (owned by the declined pod `POD-CRYPTO-RSI5070-US`)
has n>=100 forward rows (435), and it fails its gate (PF CI-LB 0.9325 <= 1.0, IR 0.05 < 0.5,
benchmark coverage 80% < 90%). Every other hypothesis is n<=16.

### What this proves, and what it does not

**Proves:** no strategy on any surface has a statistically positive edge after costs; the largest
populations are proven-negative or indistinguishable from zero; the ledger has a measurable
intrabar-mismatch rate (27.6%) with a small optimistic-error subset (22 TP-booked-on-SL-first); and
audit3's per-cell n does not always match the canonical rows for the same cell.

**Does not prove:** that any strategy is profitable - none is; that the 27.6% mismatch rate
generalizes beyond the 311 bar-covered picks; or that the 14 uncovered strategies are unbacktestable
at the signal level - they can be backtested once bars and their entry rules are wired, but the PoC
already scores their realized rows and none is positive.
