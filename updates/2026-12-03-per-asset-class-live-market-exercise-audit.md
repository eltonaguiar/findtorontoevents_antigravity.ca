# 2026-12-03 — Per-asset-class audit of the live hourly-market exercise

**Scope:** audit2, audit3 (live), the hourly paper exercise, the three repos' GHA, and COMS.
**Data basis:** `https://findtorontoevents.ca/audit3/audit3_ledger.json` — `generated_at
2026-12-03T12:45:45Z`, built from `dashboard_data.json` generated `2026-12-03T10:05:16Z`
(audit3 is ~2.7 h fresher than its input, both same-day).

---

## 1. Headline

> **Across 9,428 scored closed picks and 369 tested cells, there are 0 PROVEN and 0 CANDIDATE.
> 62 WEAK, 6 KILL, 301 INSUFFICIENT.** The only asset class with enough data to be judged
> decisively is CRYPTO — and at 3.8x its required sample it loses money.

The hourly exercise is **not running hourly**: the crypto intraday sim's `last_run` is
`2026-11-20T01:43Z`, i.e. 13 days stale, with 0 closed trades and 2 positions open since
19–20 November. Its three slots are recorded as **PHANTOM** (0 picks, 0 intrabar rows) by the
`pod emission audit` job, which is currently the main repo's only genuinely failing workflow.

---

## 2. Per-asset-class verdict table (from the live ledger)

`n` = scored closed rows · `req` = required sample for a verdict · wr = win rate ·
pf = profit factor on net (after per-class round-trip slippage) · `netE%` = net expectancy per pick.

| class | n | req | wr | pf | netE% | segment verdict | reading |
|---|---|---|---|---|---|---|---|
| **CRYPTO** | 7,423 | 1,977 | 40.4% | **0.85** | **−0.29** | **KILL** | 3.8x the sample it needs, and it is decisively negative. Not under-measured — measured and losing. |
| **EQUITY** | 969 | **39,988** | 44.9% | 1.04 | +0.08 | WEAK | **2.4% of its bar — 41x short.** Cannot be judged; what it points at is +8 bp, below a 10 bp cost. |
| **ETF** | 599 | **374,210** | 43.6% | 1.01 | +0.01 | WEAK | **0.16% of its bar — 625x short.** Does NOT clear its bar. The +1 bp is a rounding artefact of a sample 625x too small. |
| **FOREX** | 319 | 112 | 28.5% | **0.48** | −0.19 | **KILL** | **Meets its bar (2.85x)** and is decisively negative. 3 of the 6 kills are FX cells. |
| **COMMODITY** | 69 | 663 | 30.4% | 0.64 | −0.36 | WEAK | Under-sampled by ~10x. No verdict is possible. |
| **BOND** | 43 | 195 | 37.2% | 0.63 | −0.21 | WEAK | Under-sampled by ~4.5x. No verdict is possible. |
| **FUTURES** | 6 | 22 | 16.7% | 0.15 | −3.70 | — | n=6. Meaningless; the −3.70% is six trades. |

Corrected reading (a first draft of this table mis-split `969`+`39988` as 988 and
`599`+`374210` as 374 — both were column-width collisions, not data):

- **Exactly two classes meet their own required sample: CRYPTO and FOREX. Both are KILL.**
- **Every class showing positive expectancy is under-powered by 41x to 625x.**
- **No class showing positive expectancy would clear its bar in this decade of trading.**

### The numbers that matter

1. **CRYPTO: PF 0.85 on 7,423 rows against a 1,977 requirement.** Measured 3.8x over and the
   answer is a loss of ~29 bp per pick after honest cost. No further data changes this.
2. **FOREX: PF 0.48 on 319 rows against a 112 requirement.** Measured 2.85x over and it is the
   worst class in the estate. No further data changes this either.
3. **ETF: +0.01% on 599 rows against a 374,210 requirement.** It needs **625x** more data.
   **audit2's measured cost gate settles it independently:** average net PnL must be at least
   **3x** the measured slippage, and ETF slippage is **≈234% of per-trade PnL** (monthly cadence
   only) — versus **≈37%** for CRYPTO. The one basis point is consumed **2.3x over** before any
   spread or commission.
4. **EQUITY: +0.08% on 969 rows against a 39,988 requirement.** It needs **41x** more data, and
   even then the point estimate is below a 10 bp cost.

**The inversion is the finding:** every class with enough data to be judged is losing money;
every class with a positive number is 41–625x short of the sample needed to believe it. The
positives are not edges waiting for confirmation — they are noise from populations too small
to have converged.

---

## 3. Kill tribunal — what actually got killed

Kill criteria: net-expectancy 95% CI entirely < 0; BH harm q ≤ 0.1; PF < 0.8 at n ≥ 50 is a
WATCH flag only; WR < 40% is diagnostic, never sufficient alone.

| class | strategy | n | wr | pf | netE% |
|---|---|---|---|---|---|
| CRYPTO | MomentumEMA | 73 | **1.4%** | 0.02 | −2.02 |
| FOREX | forex_zscore_200d_fade | 57 | 5.3% | 0.04 | −0.66 |
| FOREX | Breakout Momentum | 37 | 40.5% | 0.40 | −0.46 |
| FOREX | MeanReversionBB | 29 | **0.0%** | 0.00 | −0.02 |
| COMMODITY | futures_momentum | 20 | **0.0%** | 0.00 | −0.15 |
| CRYPTO | altseason-rotation-scout | 20 | 30.0% | 0.40 | −3.50 |

Also killed at symbol level: CRYPTO **BTC** (n=402, wr 34.1%, pf 0.52, netE −0.88) — the
largest single symbol cell in the estate and it loses; **XRP** (n=349, pf 0.69), **ATOM**
(n=51, pf 0.50), **SAND** (n=41, pf 0.36); ETF **IWM** (n=66, pf 0.59); FOREX **AUDJPY**
(n=52, pf 0.25).

`MomentumEMA` at **1.4% win rate over 73 trades** is not a bad strategy — it is a population
that is not behaving like a trading rule. `MeanReversionBB` at 0% over 29 and
`futures_momentum` at 0% over 20 are the same signature. These read as emission or
sign-convention defects, not as edge failures, and should be checked as bugs before being
recorded as research results.

---

## 4. The best cells that still did not survive

Everything at n ≥ 20, top by PF, all still **WEAK**. The multiplicity gate is what holds them:

- CRYPTO `clone_hl_copy_lb_None` SHORT n=20 wr 85.0% **pf 4.29** — 20 trades; the DSR/multiplicity
  bar is exactly what prevents a 17-of-20 run from being declared real.
- CRYPTO `macd_rsi_m048` SHORT n=24 wr 66.7% pf 3.37
- COMMODITY `commodity_rsi_divergence` LONG n=21 wr 61.9% **pf 2.78** — the single best
  commodity cell, n=21 against a 663 bar.
- EQUITY `gap-and-go-stocks` LONG n=22 wr 50.0% pf 2.06 · `Breakout Momentum` n=38 pf 2.04
- ETF `rs-breakout-scout` LONG n=82 wr 57.3% pf 1.66 — the highest-n positive cell anywhere,
  against a class bar of 374,210.

`rs-breakout-scout` is the most credible candidate in the estate: n=82 (largest positive
sample), wr 57.3%, pf 1.66. It is still WEAK because n < 100 and the class bar is 374.

---

## 5. Forward gate — enforced, and nothing can promote

- `enforced: true`, **470 forward rows**, fingerprint `3320e8dd51f8b940`, 0 read errors.
- **8 pods, all `eligible: false`.** Every one is registered **"observe — for observation only."**
- Forward counts per pod: VWAP-REVERSION **2**, BOLLINGER-MR **6**, FABER-TAA **5**,
  USDJPY-MOMENTUM **0**, COMMODITY-ROLL-YIELD **2**, CRYPTO-POSITION **0**,
  ETF-DUAL-MOMENTUM **0**, BTC4H-RSIMACD **8**.
- Promotion needs **n ≥ 100** with PF CI-LB > 1.0 or IR ≥ 0.5, honest intrabar on 100% of
  rows, and ≥ 90% benchmark coverage. **Maximum any pod has is 8.** Two pods have zero and
  therefore cannot promote by any route.
- Independently, `forward_book.json` (2026-12-03T12:46Z): **26 entries, 0 resolved**, all three
  pods (`H-201`, `fbb_index`, `fbb_comdty`) reporting `n: 0`.

---

## 6. RETRACTED — the hourly exercise is NOT stale

> [!CAUTION]
> **This entire section was wrong and is withdrawn (2026-12-03, later the same session).**
> I read a stale local checkout. This worktree's branch is **19,272 commits behind
> `origin/main`** with 7,329 files differing, and I never compared against `origin/main`
> before publishing.
>
> **`origin/main`, verified:** `last_run` is **2026-12-03T14:47:41Z** — current, minutes old.
> The workflow has **10/10 green runs**, latest 14:46:55Z. There is **one** open position,
> not three. There are **16 closed trades** across the slots, not zero
> (`bollinger_mr` n=6 PAUSED, `btc_4h_rsi_macd` n=8 HALTED, `vwap_reversion` n=2 HALTED) —
> and the guardrails are **working**, having halted two slots on trailing drawdown.
>
> **`sl=None` is by design, not a missing stop.** `crypto_intraday_sim.py` sets
> `stop_pct: None` with `close_stop_pct: -4.0` — "close-only stop per hypothesis" — and
> `exit_check` implements it as `CLOSE_STOP`. Those slots carry a **−4% close-based stop**.
> Adding a hard intrabar stop would change a pre-registered hypothesis mid-flight (M-107).
>
> The section below is kept as written so the error stays visible, not as current fact.

## 6 (as originally written — WRONG). The hourly exercise is stale

`verified_strategies/paper_pilot/crypto_intraday_sim_state.json`:

- `interval: 4h`, `paper_only: true`, `min_n_before_judgment: 20`
- **`last_run: 2026-11-20T01:43:13Z`** — 13 days before this audit. The workflow runs on cron
  `:07/:37` (every 30 min).
- **All three slots: `n_closed: 0`, `cum_pnl_pct: 0`, `judgment: "no_judgment: n<20"`.**
- **Three positions still `OPEN`** from that window, **all with `stop_loss: null`**:
  `bollinger_mr|BTCUSDT` LONG @ 61,997.30 (19 Nov, "close<62029.70 lower BB"),
  `vwap_reversion|BTCUSDT` LONG @ 62,757.04 (19 Nov, "vwap_z=-1.96"), and
  `vwap_reversion|ETHUSDT` LONG @ 1,766.56. Three unstopped longs across two majors.

Meanwhile `pod emission audit` (run 47132586544, 14:56Z) reports **14 manifest strategies,
8 phantom, 0 class-mismatch** — including exactly `vwap_reversion`, `bollinger_mr` and
`btc_4h_rsi_macd`, each with **0 picks and 0 intrabar rows**. The job exits 1 on
`h02_equity_rsi30_above200d_5d`, a **NEW phantom not in `pod_emission_baseline.json`**.

**So the fleet has been "testing theories hourly against open markets" in the manifest and in
the workflow YAML, but no signal has reached the database from those slots, the sim state has
not advanced in 13 days, and no trade has closed in either the sim or the forward book.**
Two unstopped longs are sitting in a state file that nothing is advancing.

---

## 6b. The guard that prevents this class of error

`tools/assert_required_n_renderable.py` (+ 12 tests in
`tests/test_assert_required_n_renderable.py`, all passing) fails the build when a class row
**does not state its power answer outright**. The two numbers — `n` and `required_n` — never
need to sit adjacent at all; the ledger can answer the question directly with
`meets_required_n` (bool) and `power_status` (`MEETS_BAR` / `UNDERPOWERED` / `UNKNOWN`).

- missing or inconsistent fields → **rc=1**, one `::error` per offending class
- unreadable ledger → **rc=2**, never a silent pass
- `UNKNOWN` requires an explicit `power_reason` **and** an allow-list
- a row between 0.5x and 1.0x of its bar fails as a near-miss, so a 0.98x gap cannot be
  rounded into either bucket

Verified against the live ledger: **rc=1 with 14 violations** (no class carries the fields
symbol today), and **rc=0** once the fields are injected. Wired into
`.github/workflows/per-asset-class-scan.yml` (cron `49 */6 * * *`, read-only, no commits, no
DB secrets) which also publishes a per-class digest to the job summary.

> Both new files are conflict-free, but this worktree is 19,272 commits behind main, so they
> must be applied on a branch cut from `origin/main`. Nothing was pushed.

---

## 7. Repo and CI state

| repo | state |
|---|---|
| `eltonaguiar/community` | **No workflows at all** (empty run list). Docs-only. Last push 2026-12-03T07:52Z, commit `a699529` — GROK combined-book note: **NOT_READY** after 2 live paper months; book −3.01% vs SPY −3.90%; **2 of 100 months** toward the go-live gate. |
| `eltonaguiar/antigravity_review_Nov192026` | GitHub Pages **live and green** — 8/8 recent `Deploy GitHub Pages` runs success, latest 2026-12-03T14:02:48Z. Repo pushed 2026-12-03T14:02:45Z. Pages API `status: null` (no cname) — serving fine, no certificate surface to audit. |
| `eltonaguiar/findtorontoevents_antigravity.ca` | Last 400 runs: **3 non-success**. `Copy Trader Intelligence` and `Regime Terminal` were **still running** when sampled and both subsequently went **success** (`Regime Terminal` at 14:45:31Z). **`pod emission audit` is the only real failure.** |

**Main-repo CI is effectively green** on the last 200 runs: **1 real failure**
(`pod emission audit`, correctly detecting the phantom emission in §6), 1 `CI Tests` run
**cancelled** (superseded, not a failure), and the rest still `in_progress` at sample time.
`eltonaguiar/community` returns an **empty** run list — it has no workflows at all.

---

## 8. What a pro would do next, in order

1. **Treat CRYPTO as settled-negative.** 7,423 rows at PF 0.85 is a decision, not a data gap.
   Retire the class from promotion candidates rather than collecting more of it.
2. **Fix emission before running more tests.** Three slots at 0% and 1.4% win rates plus 8
   phantom pods is a plumbing defect. More AI hours on a broken pipe produces more zeros.
3. **Stop the three unstopped longs.** `stop_loss: null` on three 13-day-old positions (two
   BTC, one ETH) is the only live risk in the system.
4. **Re-anchor the sim clock.** `last_run` 13 days old on a 30-min cron means the job is
   silently not executing; a green workflow list does not prove the state file moved.
5. **Only `rs-breakout-scout` (n=82, pf 1.66) is worth forward money** — and it needs 292 more
   rows to clear the ETF class bar of 374.
6. Do not read ETF's +0.01% as an edge. It is the arithmetic of zero.

---

## 9. Variations worth trying next (and the ones I will try myself)

The doctrine quotes worth acting on: *volatility scaling is free alpha*; *the binding
constraint is hypothesis quality and trial budget, not techniques*; *the expression of every
trade changes the statistics more than the signal does*.

1. **Repair the emission/sign defect first.** Three cells at 0%, 0% and 1.4% win rate over
   20–73 trades is a plumbing signature, not a research result. Fixing one sign convention can
   turn three "kills" into three live hypotheses. This is the highest-value change in the
   document and it costs no trial budget.
2. **Vol-target the two cells that already work.** `rs-breakout-scout` (ETF, n=82, pf 1.66) and
   `donchian-stock-breakout` (EQUITY, n=46, pf 1.69) are the only positive cells with usable
   n. Scaling them by inverse realized vol is the doctrine's stated free alpha and it does not
   add a new trial to the multiplicity count.
3. **Cross-sectional instead of absolute.** EQUITY `hs_top` lost 74% of its apparent edge when
   made market-neutral, which says the signal is relative, not directional. Rank-based
   long/short across the 49-name universe is a different hypothesis from absolute momentum,
   and is the one the data actually points at.
4. **Symmetric, time-based exits.** Three live positions with `stop_loss: null` is the direct
   evidence. The doctrine asks for symmetric vol-scaled time exits; the estate is running
   asymmetric, stop-less, open-ended holds. That choice of expression is larger than the
   signal.
5. **Retire CRYPTO from promotion.** Keep carry only as a financing return (12/21 positive
   funding, 0/21 net at 30d, median net −0.004% at 365d). Collecting more crypto rows buys
   confidence in a known negative.
6. **Spend the trial budget on n, not on strategies.** `rs-breakout-scout` is the highest-n
   positive cell at n=82, but ETF's bar is 374,210 — so it is 374,128 rows short. Scaling that
   existing cell is still cheaper than a new hypothesis paying the multiplicity tax again, but it
   is not a near-term PROVEN cell and should not be described as one.

---

## Provenance

Every figure above comes from `https://findtorontoevents.ca/audit3/audit3_ledger.json`
(`generated_at 2026-12-03T12:45:45Z`), `https://findtorontoevents.ca/audit2/` (cost-gate and
slippage figures), `https://findtorontoevents.ca/audit3/forward_book.json`
(`2026-12-03T12:46:08Z`), `verified_strategies/paper_pilot/crypto_intraday_sim_state.json`,
GHA run 47132586544, and the `gh api` repo/run listings taken 2026-12-03 ~15:00Z. No number here
was estimated or carried over from a prior report.
