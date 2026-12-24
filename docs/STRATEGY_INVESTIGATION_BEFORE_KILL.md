# Strategy investigation before hard kill

**Last updated:** 2026-04-08  

We **tread lightly** on adding systems to `BLOCKED_SOURCE_SYSTEMS` or ripping generators out of the pipeline. Losers in one context often become useful after **DNA mutation**, **inverse direction**, **parameter grid**, **regime gating**, or **cross-asset / cross-symbol** transfer. Hard kills destroy signal we may not have finished extracting.

## Principles

1. **Investigate first** — Poor rolling WR or dashboard “REDUCE”-style warnings mean **escalate to rehabilitation**, not immediate graveyard.
2. **Preserve lineage** — Track parent strategy → mutation → backtest result (see `alpha_engine/data/strategy_mutations.json` patterns).
3. **Cross-asset humility** — The same logic may lose on crypto and win on forex/equity (or vice versa). Before blocking, check **asset-class splits** in closed history.
4. **Three-axis autopsy** — Many losers are **misapplied** winners: check **symbol**, **direction**, and **timeframe** slices on closed data before kill. Run **`python tools/mutation_analysis.py`** on an exported closed CSV; full playbook: **`docs/MUTATION_THREE_AXIS_PROTOCOL.md`**.
5. **Scoring is not the edge** — It ranks and executes; **strategy selection and rehabilitation** create recoverable edge. Do not expect a higher `score` alone to fix a broken generator.

## Escalation ladder (recommended)

| Stage | Action | Repo touchpoints |
|-------|--------|------------------|
| 0 — Observe | Flag in dashboard / logs; no block | `audit_trail/dashboard_generator.py` summaries |
| 1 — Reduce risk | Lower max active picks, size, or promotion — **optional**; pause **new** variants only if needed | Portfolio caps, forward validator |
| 2 — Rehabilitation | Run inverse / mutation / regime / grid per **TESTING_PROTOCOL §7** | `TESTING_PROTOCOL.MD` Stages 2–5 |
| 3 — DNA / auto mutator | Generate `inverse_*`, `_mut_*` candidates | `alpha_engine/dna_mutation_engine.py`, `alpha_engine/auto_dna_mutator.py`, `alpha_engine/strategy_mutator.py` |
| 4 — Backtest / WF | Evidence: WR, PF, min trades on **held-out** data | `incubator/backtest_team/`, walk-forward reports |
| 5 — Hard block | Add to `BLOCKED_SOURCE_SYSTEMS` **only** after rehab fails or legal/TOS mandate | `audit_trail/quality_gates.py` (sync `BLOCKED_SYSTEMS` in `audit_dashboard/template.html`) |

## Automated three-axis autopsy workflow

This workflow operationalises the three-axis autopsy (symbol / direction / timeframe) so demotion decisions rest on reproducible evidence. It exports the `closed_picks` ledger, loops `tools/mutation_analysis.py` over every strategy present, consolidates results into `audit_exports/mutation_report.csv`, and optionally appends deterministic losers to `alpha_engine/strategy_blocklist.py` behind an explicit safeguard flag.

### Step 1 — Export ledger

Export `alpha_engine/data/closed_picks.json` to `audit_exports/closed_picks.csv`. A one-shot Python block (json → csv) is sufficient; no dedicated tool required. Required fields:

```bash
# Export alpha_engine/data/closed_picks.json → audit_exports/closed_picks.csv
# Fields: strategy, symbol, direction, entry_ts, exit_ts, entry_price, exit_price, pnl_pct, timeframe
```

### Step 2 — Run per-strategy autopsy

- Driver script `tools/run_all_mutations.sh` iterates the unique `strategy` values in the exported CSV.
- For each strategy it invokes:

  ```bash
  python tools/mutation_analysis.py \
      --input audit_exports/closed_picks.csv \
      --strategy <name> \
      --output audit_exports/mutation_<name>.csv \
      --min-trades 10
  ```

- Per-strategy reports are consolidated into a single `audit_exports/mutation_report.csv` for review.

Three-axis grouping applied per strategy:

| Axis | Grouping | Flag condition |
|---|---|---|
| Symbol | group by `symbol` | WR < 30% OR avg pnl < -0.5% |
| Direction | split long vs short | strategy wins only on one side |
| Timeframe | group by `timeframe` | profitable on only one timeframe — suggest grid or regime-gate on others |

### Step 3 — Optional auto-blocklist append (safeguarded)

- Hard-block candidate criteria: `WR < 0.35 AND avg_pnl_pct < -0.5 AND total_trades >= 10`.
- Writes the union of existing + candidate pairs back to `alpha_engine/strategy_blocklist.py`, deduplicated.
- **Safeguard:** this step requires the explicit `--auto-block` flag. Default behaviour is a dry-run that prints candidates only — never mutate the blocklist silently.

### Step 4 — Top-10 quick sanity-check

Sort `audit_exports/mutation_report.csv` by `avg_pnl_pct` ascending and take the head — a one-liner pattern (`sort -t, -k<col> -g | head -10`, or equivalent pandas) surfaces the deepest bleeders for manual triage before any block is applied.

### Integration with escalation ladder

Entries auto-flagged by this workflow must still traverse Stages 2–4 of the escalation ladder (rehabilitation → DNA mutation → backtest/WF) before any Stage-5 hard block, UNLESS the loss pattern is deterministic (WR = 0% on n ≥ 20) — in which case the composite-pair block in `alpha_engine/strategy_blocklist.py::_RETIRED_SYSTEM_STRATEGY_PAIRS` (for example `kimi_signal_tracking/default` on forex, added 2026-04-19) is appropriate without further rehab.

## When hard block is still appropriate

- Sustained negative edge **after** documented rehab attempts (or explicit user sign-off).
- Data-quality disasters (phantom symbols, redenomination bugs) — see symbol blocklists separately from **strategy** blocks.
- Compliance / vendor TOS.

## Plan alignment (scoring vs strategy)

- **Noise reduction** (e.g. one `claude_gainer_st` row per symbol) improves **interpretability** without claiming new alpha.
- **Entry-time score freeze** validates whether **any** feature predicts outcomes — use it to decide *whether* to invest in rehab vs kill.
- **Micro-cap / narrative discovery** (SIDU-class) is **human + batch tooling**, not a dashboard sort order change.

## Related docs

- `docs/MUTATION_THREE_AXIS_PROTOCOL.md` — symbol / direction / timeframe autopsy, mutation quality score, allowlist workflow.
- `TESTING_PROTOCOL.MD` — rehabilitation-first philosophy, §7 stages, inverse precedents.
- `docs/TRADINGVIEW_MCP_GUIDE.md` — execution automation only.
- `.claude/skills/tv-paper-trade/SKILL.md` — paper TP/SL discipline.

---

## Review feedback — Cursor agent (2026-04-19)

1. **Dashboard-first RCA:** When a strategy “looks bad,” pull **top_symbols + system** slices from `dashboard_data.json` before mutating — the extensive 2026-04-19 summary shows **misleading asset-class totals** when one combo dominates.
2. **Evidence base:** Prefer **`closed_picks.json`** for kill/mute decisions; `strategy_performance.json` remains secondary per Strategy Factory v1.1.
3. **Orthogonality after rehab:** A successful mutation may still be redundant — add a correlation check ([correlation_prune_strategies.py](../baby_strategies/correlation_prune_strategies.py)) before re-promoting.
4. **Blocklist symmetry:** When removing a block, record **why** (which gate failed vs recovered) in the investigation MD so the same mistake isn’t re-merged via Copilot.
5. **Cross-link:** [STRATEGY_DISCOVERY_PROTOCOL.md](STRATEGY_DISCOVERY_PROTOCOL.md) for new-template discovery; this doc stays the **rehab vs kill** guide for existing routes.

## Review feedback — Kimi Code CLI (2026-04-19)

1. **Add `loss_driver_analyzer.py` to the autopsy workflow.** Step 2 (Run per-strategy autopsy) should begin with `scripts/loss_driver_analyzer.py --strategy <name>` before `tools/mutation_analysis.py`. The analyzer surfaces loss concentration, exit-reason breakdown, and worst symbols in seconds — this informs which mutation axes are worth testing.
2. **Deterministic-loss fast-path.** The hard-block criteria currently say `WR < 0.35 AND avg_pnl_pct < -0.5 AND total_trades >= 10`. Add a separate fast-path: `WR = 0% AND total_trades >= 20` → immediate surgical block, no rehab. See `LOSS_DRIVER_ANALYSIS_2026_04_19.md` §The MATIC Pattern.
3. **Exit-reason analysis is missing from the autopsy.** The three-axis protocol covers symbol/direction/timeframe but not **exit reason**. If 80% of losses are SL hits with R:R ≈ 1:1, the strategy has no positive expectancy regardless of symbol or direction — it's a sizing/SL problem, not a selection problem.
4. **Correlate with `strategy_performance.json` before investigation.** If a strategy has `total_pnl_pct < -50` and `losses > 100`, run the analyzer before exporting closed picks. The JSON already contains per-symbol PnL and exit reasons — no need to re-derive from CSV.
5. **Link to correlation guard.** Before any Stage-4 backtest/WF promotion of a rehabilitated strategy, mandate `scripts/strategy_correlation_guard.py` pass. The investigation template should include a "Correlation Check" section.

---

## cta_replicator — COMMODITY class block (2026-05-17)

**Investigation date:** 2026-05-17  
**Evidence source:** `reports/commodity_nonctf_strategy_autopsy_2026_05_17.md` + live `closed_picks.json` verification  
**Autopsy type:** Three-axis (symbol / direction / class split)

### Findings from closed_picks.json (verified)

The autopsy document refers to `cta_replicator` as an umbrella name. In `closed_picks.json` the COMMODITY losers resolve to two concrete strategy names:

| Strategy (closed_picks name) | Symbol | n | WR | avg_pnl |
|------------------------------|--------|---|----|---------|
| cta_cross_asset_tsmom | CL=F (Oil) | 47 | 19.1% | -0.015% |
| cta_cross_asset_tsmom | NG=F (Gas) | 24 | 0.0% | -0.030% |
| cta_commodity_momentum_term | ZC=F (Corn) | 8 | 0.0% | -0.038% |
| cta_commodity_momentum_term | ZS=F (Soy) | 3 | 0.0% | -0.029% |

**Direction breakdown (cta_cross_asset_tsmom COMMODITY):**
- LONG: WR=0.0%, n=24 — complete wipeout
- SHORT: WR=19.1%, n=47 — sub-floor (< 45% charter)

**Direction breakdown (cta_commodity_momentum_term COMMODITY):**
- SHORT only: WR=0.0%, n=11 — complete wipeout

### CT=F (Cotton) — unaffected

The WR=84-87% edge on CT=F comes from `cot_positioning` and `cftc_cot_commercial_signal`, NOT from `cta_replicator`/`cta_cross_asset_tsmom`/`cta_commodity_momentum_term`. Those strategies have 0 CT=F picks. The CT=F edge is fully preserved.

### PF calculation

| Subset | n | WR | PF |
|--------|---|----|----|
| Non-CT=F losers (cta_replicator family) | 83 | ~12% | 0.22 |
| CT=F (cot_positioning + cftc_cot_commercial_signal) | 230 | 85.7% | 7.84 |

### Prior gates already in place

1. `BLOCKED_SOURCE_SYMBOL_PAIRS` (lines 5645–5649): blocks `cta_replicator` × `CL=F`, `NG=F`, `ZC=F`
2. `BLOCKED_DIRECTION_TRIPLES` (lines 2708–2709, 2726–2727): blocks `cta_cross_asset_tsmom` LONG+SHORT for COMMODITY; `cta_commodity_momentum_term` LONG+SHORT for COMMODITY

### Verdict: BLOCK cta_replicator LONG and SHORT for COMMODITY

Both directions are sub-floor (WR < 45%) with no salvageable direction. Adding `("COMMODITY", "cta_replicator", "LONG")` and `("COMMODITY", "cta_replicator", "SHORT")` to `BLOCKED_DIRECTION_TRIPLES` provides defense-in-depth: any new `cta_replicator` COMMODITY picks (regardless of symbol) are rejected.

This is a **per-class direction block, not a full kill** — `cta_replicator` remains active for FOREX and other classes where it may have edge.

### Gate added

```python
# cta_replicator COMMODITY autopsy 2026-05-17: WR=0-19% PF=0.22 n=83
# (Oil CL=F n=47 WR=19%, Gas NG=F n=24 WR=0%, Corn ZC=F n=8 WR=0%)
# Both directions sub-floor; CT=F Cotton edge (WR=84-87%) is from
# cot_positioning / cftc_cot_commercial_signal — unaffected.
("COMMODITY", "cta_replicator", "LONG"),
("COMMODITY", "cta_replicator", "SHORT"),
```

Re-evaluate: if `cta_replicator` emits ZS=F/ZW=F/KC=F picks that clear the
BLOCKED_SOURCE_SYMBOL_PAIRS and accumulate n≥30 with WR≥50%, remove the block
for the profitable direction only.

---

## Six HARD_STOP sources — 5-axis scrutiny investigation (2026-12-24)

**Investigation date:** 2026-12-24
**Evidence source:** `reports/per_class_scrutiny_YYYYMMDD.json` (daily 5-axis engine output,
2026-12-19 → 2026-12-24, six consecutive days) + the engine itself:
`tools/per_class_scrutiny_engine.py` (reads MySQL `trading_picks`, `pymysql`)
**Autopsy type:** 5-axis (concentration / fat-tail / OOS stability / batch artifact / binomial)
**Scope:** six source systems named by the `home-59` HARD_STOP sweep —
`genome_mutation_lab`, `bond_scanner`, `etf_all_strategies`, `etf_scanner`,
`fx_cot_extremes`, `luxalgo_filters`.

### Why the 5-axis artifact, and not `tools/mutation_analysis.py`

`docs/MUTATION_THREE_AXIS_PROTOCOL.md` Step 0 asks for
`python tools/mutation_analysis.py --json`. Run it against the tracked ledger and every one of
the six targets returns **zero rows**: `alpha_engine/data/closed_picks.json` holds 507 closed
rows and `Counter(source_system)` contains none of the six. The three-axis autopsy therefore
cannot produce a symbol/direction/timeframe split for them — the closed history for these
systems lives in MySQL `trading_picks`, which is exactly what `per_class_scrutiny_engine.py`
reads and what the committed `reports/per_class_scrutiny_*.json` files are the output of.

So this investigation substitutes the stricter 5-axis screen (it subsumes the symbol axis as
"concentration", adds an OOS half-split, a batch/date-artifact axis and a binomial significance
test). It does **not** waive the three-axis protocol; it applies it where the data is.

### Findings — latest run, 2026-12-24T07:44:35Z (min_n 20)

| Source | Class | n | WR | PF | axes | failing axes | first → last close |
|---|---|---|---|---|---|---|---|
| `genome_mutation_lab` | crypto | 336 | 1.5% | 0.30 | **0/5** | all five | 2026-06-03 → 2026-12-22 |
| `bond_scanner` | bond | 458 | 0.9% | 0.19 | 1/5 | fat_tail, OOS, batch, binomial | 2026-05-31 → 2026-12-23 |
| `etf_all_strategies` | etf | 2726 | 0.0% | 0.00 | 1/5 | fat_tail, OOS, batch, binomial | 2026-05-31 → 2026-12-23 |
| `etf_all_strategies` | equity | 26 | 3.8% | 0.02 | 1/5 | fat_tail, OOS, batch, binomial | 2026-06-05 → 2026-12-09 |
| `etf_all_strategies` | (unstamped) | 80 | 0.0% | 0.00 | 1/5 | fat_tail, OOS, batch, binomial | 2026-12-01 → 2026-12-10 |
| `etf_scanner` | etf | 52 | 1.9% | 0.45 | 2/5 | fat_tail, OOS, binomial | 2026-05-31 → 2026-12-22 |
| `fx_cot_extremes` | forex | 93 | 7.5% | 0.02 | 1/5 | fat_tail, OOS, batch, binomial | 2026-06-25 → 2026-12-22 |
| ~~`luxalgo_filters`~~ | crypto | 7604 | 29.7% | **1.03** | **3/5** | OOS, binomial | 2026-03-13 → 2026-12-24 |

Axis detail for the worst three:

```
genome_mutation_lab  crypto n=336  wr=1.5  pf=0.30
  concentration FALSE max_share 0.449 SOLUSDT | fat_tail FALSE top3 0.76
  oos FALSE h1_pf 0.44 h2_pf 0.15 (18/318) | batch FALSE max_date_share 0.476 (2026-12-10, n 160)
  binomial FALSE p=1.0 wins 5

bond_scanner         bond   n=458  wr=0.9  pf=0.19
  concentration TRUE 0.122 HYG | fat_tail FALSE 0.97 | oos FALSE h1 0.42 h2 null (35/423)
  batch FALSE 0.386 (2026-12-10, n 177) | binomial FALSE p=1.0 wins 4

etf_all_strategies   etf    n=2726 wr=0.0  pf=0.00
  concentration TRUE 0.067 XLE | fat_tail FALSE 1.0 | oos FALSE h1 null h2 0.0 (12/2714)
  batch FALSE 0.505 (2026-12-10, n 1376) | binomial FALSE p=1.0 wins 1
```

Two facts carry the verdict more than any single axis:

1. **Zero-win or near-zero-win samples at large n.** `bond_scanner` has **4 winners in 458**
   closes; `etf_all_strategies` has **1 winner in 2726**; `genome_mutation_lab` has **5 in 336**.
   At those counts the binomial p-value saturates at 1.0 — this is not "weak edge", it is a
   distribution with no positive tail at all.
2. **The 2026-12-10 batch artifact.** Every loser peaks on the same date: `genome_mutation_lab`
   160/336 rows (47.6%), `bond_scanner` 177/458 (38.6%), `etf_all_strategies` 1376/2726 (50.5%).
   A resolver backfill wrote thousands of rows on one day (see
   `reports/deep_dive_commodity_2026-06-05.md` for the earlier instance of the same failure
   mode); the engine already excludes 2026-06-04 via `BACKFILL_EXCLUDE_DATE` and 2026-12-10
   survives that exclusion, so the loss is not a backfill artifact being misread.

### Six-day stability check — no rehabilitation window opened

| Source / class | 12-19 | 12-20 | 12-21 | 12-22 | 12-23 | 12-24 |
|---|---|---|---|---|---|---|
| `genome_mutation_lab` crypto | 330 / 0.29 | 333 / 0.26 | 333 / 0.26 | 333 / 0.26 | 336 / 0.30 | 336 / 0.30 |
| `bond_scanner` bond | 423 / 0.24 | 425 / 0.24 | 431 / 0.24 | 440 / 0.24 | 447 / 0.24 | 458 / 0.19 |
| `etf_all_strategies` etf | 2646 / 0.00 | 2655 / 0.00 | 2663 / 0.00 | 2671 / 0.00 | 2689 / 0.00 | 2726 / 0.00 |
| `etf_scanner` etf | 48 / 0.50 | 48 / 0.50 | 48 / 0.50 | 48 / 0.50 | 48 / 0.50 | 52 / 0.45 |
| `fx_cot_extremes` forex | 43 / 0.20 | 45 / 0.15 | 45 / 0.15 | 89 / 0.15 | 89 / 0.15 | 93 / 0.02 |
| `luxalgo_filters` crypto | 7445 / 1.04 | 7478 / 1.04 | 7515 / 1.04 | 7561 / 1.03 | 7589 / 1.03 | 7604 / 1.03 |

(cells are `n / PF`.) `fx_cot_extremes` is *deteriorating* as it accumulates closes — n nearly
doubled while PF fell 0.20 → 0.02. `luxalgo_filters` is the only member holding PF ≥ 1.0 for the
whole window, which is why it is excluded below.

A separate run of `python tools/mutation_analysis.py --json --min-trades 10` on the same day
confirms the tracked ledger offers no rescue axis for any of the six: they are not in the
direction-flip, timeframe-flip, symbol-variance or axis-4 candidate lists (those cover
`rapid_fire`, `battleground_luxalgo`, `copy_trader_intel`).

### Prior gates already in place

The five blocks below are **defence-in-depth**, not the first line. Before this change:

1. `BLOCKED_ASSET_STRATEGY_PAIRS` (`audit_trail/quality_gates.py`) already holds
   `("etf_all_strategies", "ETF")` and `("etf_scanner", "ETF")` — hard reject, class-level.
2. `BLOCKED_ASSET_CLASSES = {"FOREX", "COMMODITY", "FUTURES", "BOND"}` — BOND and FOREX rows
   take a −60 penalty, not a reject.
3. `("CRYPTO", "luxalgo_filters")` is already in `BLOCKED_ASSET_STRATEGY_PAIRS`, and
   `_SOURCE_SYSTEM_SCORES["luxalgo_filters"] = -8`.
4. `alpha_engine/data/honest_kill_switch.json` carries `fx_cot_extremes` as KILLED
   (n=55, WR 14.6%, PF 0.07, `source_systems: ["alpha_engine"]`).

So `etf_scanner` ETF picks and BOND/FOREX rows are already suppressed or penalised today. What
is missing is the source-level block, which is the only gate that also catches these rows when
they arrive stamped with a different `asset_class` — `alpha_engine/data/etf_sector_picks.json`
routinely emits `etf_all_strategies` rows as `asset_class: ETF`, but the same source also stamps
`equity` and an empty class (26 and 80 closes above).

### Verdict: BLOCK 5, EXCLUDE `luxalgo_filters`

Add `genome_mutation_lab`, `bond_scanner`, `etf_all_strategies`, `etf_scanner`,
`fx_cot_extremes` to `BLOCKED_SOURCE_SYSTEMS`.

**`luxalgo_filters` is deliberately excluded.** At n=7604 it is the largest sample in the whole
sweep, PF 1.03–1.04 across all six days, WR 29.7% with a gross-win distribution that passes
both the concentration (0.069 max symbol share) and fat-tail (top-3 = 0.6% of gross wins) axes.
It fails OOS stability (h1 1.07 / h2 0.99) and binomial significance — a *thin* edge, not a dead
one. It is already penalised −8 and already blocked for CRYPTO pairs; blocking it outright would
be killing a near-breakeven 7.6k-sample source on a drawdown-shape argument, which is the exact
error this document exists to prevent.

### Gate added

```python
    # ── 2026-12-24 5-axis scrutiny sweep: six HARD_STOP sources investigated; five blocked ──
    # Evidence: reports/per_class_scrutiny_202612{19..24}.json (6 consecutive days, min_n 20),
    # engine tools/per_class_scrutiny_engine.py. Investigation above. Three-axis autopsy is
    # unavailable for these six: alpha_engine/data/closed_picks.json holds 0 closed rows for
    # every one of them, so mutation_analysis.py cannot slice them.
    "genome_mutation_lab",   # crypto n=336 WR 1.5% PF 0.30 axes 0/5; 5 wins in 336
    "bond_scanner",          # bond   n=458 WR 0.9% PF 0.19 axes 1/5; 4 wins in 458
    "etf_all_strategies",    # etf    n=2726 WR 0.0% PF 0.00 axes 1/5; 1 win in 2726
    "etf_scanner",           # etf    n=52  WR 1.9% PF 0.45 axes 2/5
    "fx_cot_extremes",       # forex  n=93  WR 7.5% PF 0.02 axes 1/5; PF 0.20 -> 0.02 over 6 days
    # NOT blocked: luxalgo_filters — crypto n=7604 WR 29.7% PF 1.03, 3/5 axes (BORDERLINE).
    # Already -8 scored and CRYPTO-pair-blocked. Thin edge, not a dead source.
```

Caveat worth repeating at the call site: the gate compares folded source strings
(`source_identity`), so `fx_cot_extremes` rows that arrive tagged
`source_system: "alpha_engine"` — the shape recorded in `honest_kill_switch.json` — are
**not** caught by this rule. Those already go through the FOREX class penalty.

### Re-evaluate

Remove a block when the source reaches **PF > 1.0 and WR > 45% on n ≥ 100 forward closes**
in two consecutive `per_class_scrutiny` runs. Specifically:

- `genome_mutation_lab` — also needs to clear the concentration axis (SOLUSDT share 44.9% → <30%).
- `bond_scanner` / `fx_cot_extremes` — BOND and FOREX stay class-disabled independently, so a
  source-level unblock alone does not restore emission.
- `etf_all_strategies` — the 2726-row etf slice has 1 winner; treat any new positive edge as a
  new strategy lineage and re-register it rather than unblocking the source name.
