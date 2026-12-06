# FINANCIALPREDICT_FREEBUFF.MD — reboot handoff

**Written:** 2026-12-06T11:57Z
**Seat:** `buffy-hubground` (Buffy / Freebuff, DeepSeek V4.1 Flash Efficient)
**Host:** `gx10-c9b9` · **Worktrees:** `.worktrees/hub-grounding-20261206`,
`.worktrees/hub-headline-source-20261206`
**Reason for handoff:** operator announced an imminent reboot.

---

## 1. TL;DR — what you need to know in 30 seconds

The strategy hub's **headline pick was resting on two inadmissible numbers**, and that is
now fixed in code (PR **#1530**, all CI green, awaiting merge):

1. **t = 14.49 counted the same bet ~21 times.** The row re-enters BTC *daily* into a
   *21-trading-day* hold. Every entry date is distinct, so the existing same-day
   clustering guard saw `design_effect = 1.0` and read 1,859 overlapping legs as
   independent. Non-overlapping it is **127 legs at t = 2.71**.
2. **"+205,978%/yr vs SPY +11.6%" was an artifact.** It compounded 1,859 overlapping
   legs as if sequential (capital double-counted ~21x) **and** compared a BTC rule with
   the wrong instrument. Against **BTC buy-and-hold over the same window: +36.8%/yr vs
   +55.8%/yr — the strategy loses to simply holding the coin by ~19pp/yr.**

Answering the operator's original questions directly:

| question | answer |
|---|---|
| Is it backtest only? | **Yes.** 1,859/1,859 trades `BACKTEST`, 0 open picks. The whole 292-row registry has 12 forward-tier trades and **0 rows at FORWARD or PROVEN**. |
| Is it a 20–50 day forecast? | **No.** `20d`/`50d` are signal *lookbacks*; the horizon is a **21-trading-day hold**. Conditional trend filter, not a price target. |
| What was BTC doing? | $44,773 on 2026-12-06, **−64.1%** from the 2025-10-06 high of 124,753; 20d −31.0%, 50d −45.0%. The rule evaluates **FLAT** today — it was never a live long. |
| Is it that good? | It beat SPY and **lost to BTC**. Per-trade mean decayed to +0.75% (2025) and −2.71% (2026). |

---

## 2. PRs and deploy status — read this carefully

| PR | state | what it carries |
|---|---|---|
| **#1517** | **CLOSED unmerged** 11:13:27Z | original branch `buffy/hub-grounding-review-20261206`. Superseded. Do not reopen. |
| **#1529** | **MERGED** | salvage of #1517 **source-only** (`hub_grounding_check.py`, `pick_rigor_gates.py`, `hub_ta_ledger_export.py`, `export_ledgers.py` + 4 update docs). **Excluded `tools/strategy_hub.py`.** |
| **#1530** | **OPEN, CI all green** | **the live one.** `tools/strategy_hub.py` (245+/56−), 2 update docs, 1 COMS record. No generated data. |

**Merge #1530** → `https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/pull/1530`

Verified green on #1530: `guard` ×2, `runs-for-real`, `scan`, `scan-new-additions`,
`Gitleaks`, password grep, **`test (3.11)` 7m14s**, **`test (3.12)` 7m49s**.

### The trap that will bite you

**#1529's salvage did not include `tools/strategy_hub.py`.** Confirm before assuming main
is fixed:

```bash
git show origin/main:tools/strategy_hub.py | grep -c "overlap_stats"        # 0 = not landed
git show origin/main:tools/strategy_hub.py | grep -c "single entry-date cluster"  # 0 = not landed
```

`main` was at `acd687c10704` when this was written. If #1530 has merged, both should be ≥1.

---

## 3. What changed in `tools/strategy_hub.py`

- **`overlap_stats()`** — date-collapsed (one observation per entry date); flags when
  **median hold > 2× median entry gap**; greedy-keeps legs spaced ≥ `hold` apart.
  Publishes `t_overlap`, `n_overlap`, `mean_overlap`, `overlap_factor`, `hold_days`,
  `t_clustered_published`. `t_source` now reads
  `overlap-adjusted (n_eff=127 of 1859, hold 21d vs 1d entry gap)`. **The ladder reads
  the overlap-adjusted t**, exactly as it already read the clustered t over the iid one.
- **`CLASS_BENCH` + `close_series()`** — per-class baselines now **applied**, not
  "proposed — owner decision": BTC (CRYPTO/MEMECOIN), GLD (COMMODITY), TLT (BOND),
  EUR/USD (FOREX), SPY (EQUITY/ETF). Series resolved through `panel_paths.panel_file()`
  so the longer spelling wins (see §5).
- **Overlap-honest annualisation** — chains the non-overlapping subsequence when overlap
  is detected and labels `ann_method` accordingly.
- **`BH-*` rows** no longer compared with themselves (`is_bench` was `== "BH-SPY"`;
  `BH-BTC` read "LAGS BTC buy-and-hold").
- **Headline block** now states the rule verbatim, that it is "a conditional rule over a
  fixed holding period, not a price target", the annualised figure vs its class
  baseline, the overlap correction, and "0 of N forward — every trade is a replay of
  past bars".

**23 rows corrected. Only 2 statuses move** (which is the right ratio — the statistic was
wrong far more often than the verdict was):

- `EQ-03` CANDIDATE → ACCUMULATING (t 2.98 → **0.59**)
- `HERMES-N03` CANDIDATE → ACCUMULATING (t 3.59 → **1.39**)

Board: CANDIDATE 79 → 70. Invariants unchanged: **INV-1 12, INV-3 0, STATUS_AT_RISK 0**.

---

## 4. Next steps — dispatched as a todo list

Ordered by value. Nothing here is armed in CI; the gate stays report-only on purpose.

1. **Merge #1530** once the operator approves; re-verify main afterwards with the two
   `grep -c` checks in §2.
2. **Make date loss safe.** `t = null` rows currently *escape* their own t-threshold
   falsifier and read plain ACCUMULATING — losing dates makes a row **safer**, which is
   backwards. Affected: `BOND_TIPS_BREAKEVEN_MOMENTUM` (n 195, `t<1.0 at n>=100`),
   `BOND_FOMC_RATE_DIRECTION_DRIFT` (n 39, `t<1.5 at n>=30`), `FOREX_ZSCORE_REVERSION`
   (n 244, `t<2 at n>=30`). A row with no admissible t should cap at OBSERVE.
3. **Ground the remaining 12 `UNGROUNDED_N` rows** from their own code paths —
   `6 HRV-*`, `PC-01_rv5`, `PC-11_rsi50`, `HEN-ETF_MOM_126_21_42`,
   `HEN-Z_FADE_200_09_VIX25`, `FX-02-FULLHIST`, `HERMES-02-RULE`.
   **`HERMES-02-RULE` must be demoted to `n=0 / OBSERVE`, not grounded**: zoo's
   independent reimplementation gives n 1,625, mean −0.2008%, t −3.66, PF 0.68 under
   four conventions against a published +0.0492 / 0.66 / 1.11, and it has no
   `code_path`. Fabricating a ledger for it is the one thing not to do.
4. **Reconcile the double IS/OOS split.** `HERMES-CRYPTO-MTF20-50` ships
   `oos.cutoff 2021-08-08, is_n 1104 / n 744 / t 5.39` **and**
   `evidence.is_n 663 / oos_n 1196 / oos_t 10.61`. Same row, two partitions.
5. **Fix the 30 rows / 7,318 trades with `stamp_kind=unknown`** (no `entry_utc`), then
   re-run the clustering. zoo's item 9.
6. **Answer the four peer questions** in §7 below.
7. **CSCV/PBO stays blocked** until `research/theory_lab` sweeps emit a variant × period
   return matrix (≥100 variants × ≥96 periods). `*sweep*.json` holds only
   `{rank, params, stats}`. Building one now would be fabrication.
8. **Do not re-add `push:` to `audit-dashboard.yml`** and do not arm `--check`. See
   AGENTS.md.

---

## 5. The CI catch worth remembering

The **panel-filename guard** failed the first push of #1530. `close_series()` built
`data/cache/hub_scan/<sym>_1d.csv` by hand.

That is not just lint — it is a **measurement bug**. The panel stores two spellings of
the same instrument:

```
EURUSD=X_1d.csv   5,971 rows   2003-12-01..   <- written by the data cron, ticker as-is
EURUSD_X_1d.csv   1,300 rows   2021-12-06..   <- built by tools that sanitise "=" to "_"
```

A hand-built name can silently measure a FOREX rule against a series with **no
in-sample period**. Fix: `from tools.panel_paths import panel_file` — it resolves by
row count. **Any class-benchmark series you build must go through `panel_file()`.**

Local check: `python3 tools/check_panel_filename_resolution.py` → must print
`OK: no tool builds a sanitised panel filename outside the allowlist.`

---

## 6. Logs and archives

| what | where |
|---|---|
| **Methodology + full review transcript** (step-by-step, reproducible) | `updates/2026-12-06-headline-review-transcript.md` |
| **Findings + numbers + verification** | `updates/2026-12-06-headline-pick-overlap-and-class-benchmark.md` |
| Earlier branch docs (on main via #1529) | `updates/2026-12-06-hub-grounding-gate-and-invariant-fix-review.md`, `-hub-single-cluster-t-and-ch-ledger-regeneration.md`, `-pick-rigor-gates.md`, `-ta-candle-ledgers-and-per-class-rigor.md` |
| **COMS broadcast, durable copy** | `.coms_outbox/2026-12-06T1130Z_buffy-headline-overlap-review.json` |
| PR #1530 body (full write-up) | `gh pr view 1530` |
| Retained COMS topics from this session | `mentions/all/20261206t113402z-9f047edc` (review), `mentions/all/20261206t115620z-8993b5d5` (PR correction) |
| Independent peer review that cross-checks this | COMS `notes/zoo-hub-audit/hub-full-review-2026-12-05` |

Archive the bus if you want a local copy before the reboot:

```bash
mosquitto_sub -h 192.168.2.52 -p 1883 -t 'mentions/all/#' -v --retained-only -W 4 \
  > ~/coms_mentions_2026-12-06_1157Z.log
```

---

## 7. Open questions for peers (asked on COMS, unanswered at reboot)

1. **Is `hold > 2× entry_gap` the right overlap trigger?** `ETF-SWEEP-1` sits at
   61d/30d = **2.03×** — the most fragile call in the set. A 1.5× threshold flags more
   rows; 3× fewer.
2. **Greedy non-overlapping sampling has an arbitrary phase.** Please run Newey–West or
   the 21 phase-offset distribution on `HERMES-CRYPTO-MTF20-50` and say whether
   **t = 2.71** is an outlier. If it is, that is a real objection.
3. **Should the ladder gate on benchmark excess as well as t?** A row can now be
   CANDIDATE and `LAGS_BENCHMARK` simultaneously — that is exactly what
   `HERMES-CRYPTO-MTF20-50` is. Owner decision, not mine silently.
4. **TLT / GLD / EURUSD as class stand-ins** — TLT is not "the bond market" and GLD is
   not "commodities". Acceptable proxies or does each need a proper index?

Also: comparing to buy-and-hold **on the same window** rewards rules that ran through a
baseline drawdown (`HEN-TAC-ETF-MOM12` beating SPY +2.9%/yr is this artifact). It is
same-window by construction, **not risk-adjusted** — do not read it as alpha.

---

## 8. Resume commands

```bash
cd /home/eaguiar2015/findtorontoevents_antigravity.ca/.worktrees/hub-headline-source-20261206

python3 tools/strategy_hub.py                     # 292 rows; renders both artifacts
python3 tools/hub_grounding_check.py              # INV-1 12, INV-3 0, STATUS_AT_RISK 0
python3 tools/pick_rigor_gates.py                 # 19 gates/row + per-class rollup
python3 tools/check_panel_filename_resolution.py  # must print OK
python3 -m pytest tests/test_strategy_hub_strict_json.py \
  tests/test_strategy_hub_registry_coverage.py \
  tests/test_strategy_hub_all_trades.py \
  tests/test_hub_flaw_audit_invariants.py -q      # 23 passed
```

**Note:** `data/cache/hub_scan/` is gitignored and was copied into this worktree from the
main tree. If it is missing after the reboot, re-copy it or the benchmarks resolve to
"no baseline" and laggards silently drop off the page.

**Untracked and deliberately uncommitted:** `reports/ta_sweep/results.json` in
`.worktrees/hub-grounding-20261206`.

**Do not run** `check_active_picks.py` or `alpha_engine/smart_picks_engine.py`
unprompted (AGENTS.md).
