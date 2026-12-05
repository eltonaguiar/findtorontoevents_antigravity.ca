# strategies.html full review — tabs, TOC, and whether any backtest or forward test can actually be proven

Reviewed at the request: *"review http://localhost:8099/strategies.html#library and update COMS, with a
full review, including adding a table of contents, or and what each tab is for, does it make sense? do we
need all those tabs, are you clearly about to replicate and prove any given backtest and/or forward test
results, why or why not, what is missing, do you have the trade entry open date/time EST and closed
date/time EST? is P/L unrealized? realized? etc."*

This is a review, not a fix. I did not modify [`tools/strategy_hub.py`](tools/strategy_hub.py) or any
generated hub artifact — that file is shared and hot-edited by other agents, and the page regenerates
every ~3 minutes. Where I recommend a change, the change is specified as a patch for the hub owner in
§9, not applied by me.

## 0. Snapshot registry — every number below belongs to one of these

The hub regenerates continuously (observed: 01:34Z → 03:10Z took the page from 1,914,261 B to over
2.4 MB and the row count from 215 to 252). A number without a snapshot id is worthless here, so:

| id | `generated_at` | rows | closed trades | html bytes | html sha256[:16] | hub json sha256[:16] | trade_log sha256[:16] |
|---|---|---|---|---|---|---|---|
| **S1** | 2026-12-05T02:27:10.889859+00:00 | 242 | 64,652 | 2,454,519 | `83019be1c7a088a9` | `2432bab4c57102bd` | `cf46274a697f6c98` |
| **S2** | 2026-12-05T02:41:27.759266+00:00 | 252 | 66,395 | — | — | `ff6414253d29f68a` | `fb47a60ac45baa10` |
| **S3** | 2026-12-05T03:10:39+00:00 | 252 | — | — | `c82192721eef2926` (hub json) | — | — |

Structural findings (tabs, panels, TOC, column set, drilldown fields) are stable across S1–S3; counts
are quoted with the id they came from. S1 is the snapshot the #library anatomy was measured on; S2 is the
snapshot the reconciliation (§5) ran on; S3 is a second read-only pass that confirmed the §5 problem set
is not a snapshot artifact.

## 1. Answer first

**Does the tab structure make sense?** Mostly yes — the seven tabs each answer a different question and
none of them is redundant in content. But it has three real defects: there are **8 panels behind 7
buttons** (one unnamed panel rides the Forward tab), the **TOC is Overview-only and describes tabs rather
than the sections inside them**, and **every tab re-renders the same six-question TL;DR**, so the page
answers "what am I looking at" seven times and "where is X inside this tab" zero times.

**Can I replicate and prove any given backtest?** For **154 of 252 rows (61.1 %)** I can prove the hub's
published statistics are exactly what its own durable trade log implies (verdict `MATCH`, snapshot S2).
That is *internal* consistency, not backtest correctness. **37 rows (14.7 %) fail that bar**: 18 publish
numbers their own ledger contradicts (`DRIFT`) and 19 publish a trade count with **zero** per-trade rows
behind it (`NO_LEDGER`, collectively claiming 16,758 trades the log does not contain). Only **76 of 252
rows (30.2 %)** declare a universe, which is the hard ceiling on how many backtests a stranger could ever
re-run from code alone.

**Do I have entry open date/time EST and closed date/time EST?** Yes, in the durable log — `trade_log.csv`
carries `entry_utc`, `entry_et`, `exit_utc`, `exit_et` (23 columns total; ET rendered with the zone
abbreviation, e.g. `2026-12-03 11:56 EST`). The catch is **resolution, not presence**: at S1 only
**2,579 of 64,652** closed trades (4.0 %) carry a real intraday clock; **59,967** are date-only daily bars
and **2,106** have no parseable stamp at all. For those, "entry time EST" means the modelling convention —
daily bars are modelled at 16:00 ET — not an observed fill time.

**Is P/L realized or unrealized?** Closed-trade P/L is **realized, after cost**: the hub prints the
convention itself in the Audit tab — `net_pct = (exit_px - entry_px) / entry_px * side_multiplier -
cost_bps_rt/10000`, with `gross_pct` pre-cost. **Unrealized P/L exists in exactly one place**, the Live
Signals table (`unrealized net` column, from `research/hermes_edge_lab/forward_state.json`). The Library
drilldown shows an open pick's symbol/side/entry price/entry timestamp/TP/SL but **no current mark and no
unrealized figure** — so a reader can see an open position and cannot tell what it is currently worth.

**What is the biggest single improvement available?** Split the Library's inline payload out. The page is
2,454,519 B at S1; `<table id="hub">` is **94.2 %** of it and the per-row `data-detail` JSON blobs are
**75.2 %** (242 blobs, 1,845,341 B). Those blobs buy the reader **at most 5 sample trades per row** (150
rows have exactly 5, 84 have none) and are the reason the page cannot grow. The full per-row ledgers now
exist as static sidecars — 172 CSVs under [`docs/strategy_hub/ledgers/`](docs/strategy_hub/ledgers:1),
14 MB, all 66,395 trades, hash-pinned (§8) — so the drilldown can fetch what it needs instead of
shipping 5 examples of everything to every reader.

## 2. What each tab is for, and whether it earns its place

Nav is generated at [`tools/strategy_hub.py:3707-3714`](tools/strategy_hub.py:3707) as `<nav id="tabs">`
with `data-t` buttons (not `data-tab`). Panel bodies are `<div class="tp" id="tp-<name>">`. Byte weights
measured on S1:

| Button (label, subtitle) | Panel | Bytes | % of page | What it actually answers | Verdict |
|---|---|---|---|---|---|
| Overview — *the result, first* | `tp-overview` | 21,574 | 0.9 % | The verdict before detail: counts, the TOC, "before quoting any number", Path to real money per class | **Keep.** Right call to lead with the result. |
| Strategy Library — *242 rows* | `tp-library` | 2,334,510 | **95.1 %** | Every registered rule, sortable, click-through ledger | **Keep, restructure** (§3, §8) |
| Forward Lab — *live paper book* | `tp-forward` (+ `tp-forward2`) | 13,463 + 7,497 | 0.9 % | Rules frozen before the result: pre-registered tests, forward clock, realized-vs-expected, OPEN picks, LATEST CLOSED picks | **Keep, fix the hidden panel** (§4) |
| Live Signals — *confirmed paper fills* | `tp-livesig` | 4,900 | 0.2 % | The only unrealized P/L on the site: 6 open positions, marks, days held, exit due | **Keep — but it overlaps Open Picks** (§4) |
| Gate-Panels — *11 audit panels* | `tp-gates` | 23,243 | 0.9 % | Audits **of the gates themselves** (Panels A–I, H1/H2), multi-model, engine-computed | **Keep.** Genuinely different object: it audits the judge, not the strategy. |
| Audit & Data — *provenance, integrity* | `tp-audit` | 15,382 | 0.6 % | Data trust (feeds, freshness, timestamp resolution, timezone + P/L conventions), known holes, trade shape | **Keep.** This is where §6/§7 answers live. |
| Methodology — *ELI5, ladder, rules* | `tp-method` | 22,973 | 0.9 % | Glossary (14 terms), variation lab, status ladder, Evidence column, Column meanings | **Keep, but merge the glossary need** (§4) |

**Do we need all seven?** Yes, with two conditions. The content partition is sound — Overview = verdict,
Library = rows, Forward = pre-registration, Live Signals = marks, Gates = audit-the-audit, Audit =
provenance, Method = definitions — and a reader who wants "is this real" can reach that in one click.
What is *not* justified is that six of the seven panels each render a full `.tldrbox` answering the same
six questions (What this section tried to do / What it actually has / Does the evidence show a strategy
that consistently beats the market? / Best strategy so far / Forward or backtest? / Where to read the
exact trade logs). Those six questions are asked once per tab and answered with **the same registry-wide
numbers** every time — e.g. at S1 every TL;DR repeats "Best strategy so far: `top3_mom126_skip21_hold42` ·
ETF · buffy · CANDIDATE — 765 closed trades, +1.747 % per trade after cost, t=5.61, PF 1.94". That is
honest duplication (it never lets a tab be quoted out of context), but it is also why the page needs a
panel-level TOC: the TL;DR tells you the verdict, not where the thing is.

## 3. The Table of Contents — one exists, and it is not enough

A TOC already exists, at offset 10,957 of S1, inside `tp-overview`:

```html
<details class="toc" open><summary>Contents &mdash; what each tab answers</summary><ol>
<li><a href="#overview">Overview</a> <span class="what">&mdash; the result first: counts, the ladder to real money, per-class performance.</span></li>
<li><a href="#library">Strategy Library</a> <span class="what">&mdash; every registered rule with its closed-trade record.</span></li>
... 7 items total ...
</ol></details>
```

Two limitations, both structural:

1. **It is only visible on Overview.** It sits inside `tp-overview`, so a reader deep-linked to
   `#library` or `#gates` — the way COMS notes and drilldown links actually deliver readers — never sees it.
2. **It indexes tabs, not sections.** The page has 24 named/unnamed sub-sections (h3 + `<details>`
   summaries) across the panels, and none of them are reachable from the TOC. Measured inventory at S1:

| Panel | Sub-sections (h3 / details-summary) |
|---|---|
| `tp-overview` | Contents (the TOC itself) · Before quoting any number from this page · Path to real money — the closest row in each class, and exactly what is missing · Show the exact gate and the full list |
| `tp-audit` | Data provenance & integrity — feeds, freshness, known holes · Trade shape — the lab's `trend_vol` rule: PF 2.4 at a 24 % win rate is not a standing edge |
| `tp-forward` | The forward clock — pre-registered tests, gate progress, realised vs expected · Pre-registered forward tests — the clock started before the result · Realized vs expected — the clock on each pre-registered test |
| `tp-livesig` | *(none — table only)* |
| `tp-gates` | Panel A · B · C · D · D2 · E · F · G · H1 · H2 · I (11 panels, each its own `<details>`) |
| `tp-method` | Glossary (14 terms) · Variation lab · How this page works, and what every label means · Status ladder — computed only from closed, cost-net trades · Evidence column · Column meanings |
| `tp-forward2` | *(none — OPEN picks table + LATEST CLOSED picks table)* |
| `tp-library` | Each row against buying and holding its own class (the baseline leaderboard) |

Most of these have **no `id` attribute**, so they cannot be linked to. The fix is not a second TOC; it is
(a) hoisting the TOC out of `tp-overview` so it renders above every panel, and (b) making it two-level —
tab → its sections — with ids generated by the renderer rather than hand-typed. Patch in §9.

## 4. Structural defects worth fixing

**4.1 Eight panels, seven buttons.** `tp-forward2` (7,497 B at S1) is a real panel with real content —
OPEN picks with entry in both UTC and ET, a per-class open-pick audit that explicitly lists which classes
are empty, and LATEST CLOSED picks with entry/exit px, both timestamps, hold, net %, and a `stamp` quality
column — but it has no button and no heading. It is switched in by the tab map
`forward:['tp-forward','tp-forward2']`. Its content is arguably the most auditable thing on the Forward
tab, and it is the only panel a reader cannot navigate to by name. Either give it a heading and a TOC
entry, or fold it into `tp-forward`.

**4.2 Open picks appear twice, inconsistently.** `tp-forward2`'s OPEN table shows
`symbol side entry px entry (UTC) entry (ET) TP SL expires agent/row` — 1 open pick at S1 (SPY LONG 739.63,
entry `2026-12-03 16:56` UTC / `2026-12-03 11:56` EST, TP 749.01, SL 734.94, expires 2026-12-10).
`tp-livesig` shows 6 open paper positions with `entry fill / entry px / stop / last close / unrealized net /
days held / exit due`. The two tables disagree in population (1 vs 6) because they read different sources
(`open_picks` from rows with a declared bracket vs `research/hermes_edge_lab/forward_state.json`), and the
page does not say so next to either table. A reader comparing "how many open positions do we have?" gets
two answers. This is the same split-brain the pick-audit found in the ladder, one layer up.

**4.3 The Library's payload ceiling.** At S1: 2,454,519 B page; `<table id="hub">` 2,311,117 B (**94.2 %**);
`data-detail` blobs 1,845,341 B (**75.2 %**), 242 blobs averaging 7,625 B each, **52 keys per blob**
(`id name agent class status tier side rule falsifier hold cost_bps_rt horizon required_n data_source
window universe symbols open_pick status_source source_file last_trades code_path code_ok n_clusters
t_iid t_source design_effect falsifier_state source_doc benchmark by_symbol span stamp_mix split last_trade
staleness_days gross_mean_pct net_mean_pct cost_drag_bps bar_resolution intrabar_check forward oos_split
oos_contradicts forward_blocked rule_is_id side_conflict cluster_sign_flip post_hoc ladder notes audit3`).
`by_symbol` is populated for 142 of 242 rows. `last_trades` distribution: **150 rows × 5 trades, 5 × 1,
2 × 2, 1 × 3, 84 rows × 0.** So the page pays 1.85 MB to show a reader 5 of up to 15,166 trades for one
row (`FU-01` alone has 15,166). That is the wrong trade, and §8 shows the cheap replacement.

**4.4 The library table is doing 17 jobs and the CSV export is blind to the rest.** Columns are
`Class · Agent · Strategy · Side · Horizon · Status · evidence · n · gross→net · mean net % · t
(per strategy) · PF · data · code · falsifier · blocked/why · Drilldown v4` (colSpan 17 in the drilldown).
The export in the sidecar [`tools/strategy_hub_qol_searchcsv.js`](tools/strategy_hub_qol_searchcsv.js:1)
scrapes the visible cells of the filtered view — useful, but it exports 15 of the 52 fields the row
actually has, and re-parses text (so `t` comes out as whatever is displayed, clustered or not). The
durable answer to "give me the data" is already `trade_log.csv` plus `strategies_hub.json`; the export
button should link to those, not compete with them.

## 5. Can a given backtest be replicated and proven? Verdict, per row.

Two independent instruments, both stdlib-only and read-only, both verified by me after they were built:

**(a)** [`research/hub_replicability/check_replicability.py`](research/hub_replicability/check_replicability.py:1)
— classifies whether the *code to re-run* a row exists. Snapshot hub 01:51:02Z, 222 rows:
**class A 8** (unique, resolving `code_path`), **class B 159** (shares a script with other rows, so there
is no per-rule selector to invoke), **class C 55** (no `code_path` at all). Distinct code paths 35.
Flags: `universe` declared 76, `cost_bps_rt` 199, per-trade ledger 139.

**(b)** [`tools/hub_ledger_export.py`](tools/hub_ledger_export.py:1) — new this session, and the one that
answers the question at full population. For every row it pulls that row's records out of
`trade_log.csv` and re-derives n, mean net %, PF, trade-level t, entry-date-clustered t, n_clusters,
design effect, and first/last date — **importing** [`clustered_stats()`](tools/strategy_hub.py:87) from
the hub itself rather than reimplementing it, so the re-derivation cannot diverge from the hub's own
definitions. Verdicts at **S2** (252 rows, 66,395 trades, 172 distinct `row_id`s in the log, run time
0.57 s):

| Verdict | Rows | % | Meaning |
|---|---|---|---|
| `MATCH` | 154 | 61.1 % | published n equals the log's n and every published stat agrees within tolerance (n exact; % within 0.005 absolute / 0.001 relative) |
| `DRIFT` | 18 | 7.1 % | n agrees, at least one published stat contradicts the log |
| `NO_LEDGER` | 19 | 7.5 % | row publishes n>0 but the log contains **zero** rows for it |
| `SUBSET` | 0 | 0.0 % | log holds a partial window — tested, found nothing: every ledger has exactly the claimed n |
| `NO_CLAIM` | 61 | 24.2 % | row claims no trades (BLOCKED_ON_DATA, pre-registered, ACCUMULATING) — correctly unverifiable |

Trade-weighted, the skew is worse than the row-weighted view: `MATCH` rows cover 61,726 of 66,395 trades
(93.0 %), while the 19 `NO_LEDGER` rows **claim 16,758 trades that the log does not contain**.
`--check` exits **2** (canary_fail 37). Re-run read-only against S3 gave MATCH 155 / DRIFT 18 /
NO_LEDGER 19 / NO_CLAIM 60 — one verdict flip — so the 18 + 19 problem set is not a snapshot artifact.

The 18 `DRIFT` rows split into two kinds, and the split matters:

- **7 rows, `ledger_lost_dates`.** The log has the trades but 19 `row_id`s / 3,393 trades have
  `stamp_kind=unknown`, i.e. no usable entry or exit date, so clustering collapses to `n_clusters=1`
  while the hub published 17–319 clusters and a design effect of 2.5–803. The hub's published clustered t
  cannot be reproduced from the log it published. Examples: `R6_crypto_rp_mom_top3` (n 803, published
  t 3.0, `n_clusters` 319 vs 1), `HNB4-PENNY-DIPBUY` (n 347, t −1.08, 296 vs 1), `R18_crypto_monthly_rp_mom`
  (n 213, t 1.44, 76 vs 1), `R13_meme_rev` (n 53, t 5.94, 34 vs 1), `R2_best_six_months` (n 102, t 2.20,
  17 vs 1), `HNB4-FUT-GAP-REV` (n 234, the only row whose declared `t_source` contradicts the basis that
  actually reproduced it).
- **11 rows, mostly `win_rate` unit disagreement.** 10 of the 18 DRIFT are win-rate-only: the hub publishes
  `win_rate` as a fraction on some rows (`FU_NQ_TREND` 0.769) and a percent on others (`FU_ES_TREND` 0.70),
  while the ledger re-derives 78.571 % and 72.727 %. The comparator accepts either polarity, which is
  precisely what turns these into disagreements rather than unit artifacts — i.e. the published value is
  wrong by more than rounding, not mislabeled. `E1-MIMO` publishes 64.5 against a re-derived 71.598.

**What `MATCH` does and does not prove.** A `MATCH` proves the hub's published arithmetic agrees with the
hub's own durable ledger. Nothing more. If the log was written by the same code that computed the stats,
they agree on the same wrong numbers. `MATCH` is an **upper bound on internal consistency, never a lower
bound on backtest correctness.** Proving a backtest requires running the row's `code_path` over a declared
universe, window and cost — and that is possible for at most the **76 rows (30.2 %) that declare a
universe**.

**Actual re-runs attempted, with outcomes** (not counts — real executions):

| Row | Method | Result |
|---|---|---|
| `ETF-SWEEP-1` (`top3_mom126_skip21_hold42`) | re-ran its declared script over the cached panel | **REPLICATED** — n 765, mean 1.7469 %, PF 1.94, window exact. Only mismatch: hub displayed clustered t **5.61** while the script computed iid t **6.89** — a labeling problem, not a backtest problem |
| `CR-02` | re-ran through the registry rule map (`rm.RULES` id mapping) | **REPLICATED** — n 13, mean 3.7255 %, PF 2.16 |
| `HERMES-02-RULE` (`forex_zscore_200d_fade`) | prose spec only; re-implemented under 4 conventions | **NOT REPRODUCIBLE** — reimplementation n 1,625, mean −0.2008 %, t −3.66, PF 0.68 against published +0.0492 % / t 0.66 / PF 1.11. It is also one of the 19 `NO_LEDGER` rows (n 1,631 claimed, 0 rows in the log) |

So: of three rows chosen for effort, two reproduce exactly and one cannot be reproduced at all — and the
one that failed is a row the hub is displaying with a positive mean.

## 6. Entry open date/time EST and closed date/time EST

**Yes, present — and the resolution is the honest problem.**

- `trade_log.csv` header, verbatim at S2 (23 columns): `trade_id, agent, row_id, row, symbol, side,
  entry_utc, entry_et, exit_utc, exit_et, hold_days, gross_pct, net_pct, cost_bps_rt, exit_reason, tier,
  tp, sl, tie_break, stamp_kind, entry_px, exit_px, bracket_ok`. Both a UTC and an ET column exist for
  entry *and* exit; ET carries the zone abbreviation, so a 23:00 EST fill correctly shows as the previous
  UTC day.
- Completeness across 57,779 rows (earlier snapshot): `entry_utc`/`entry_et`/`exit_utc`/`exit_et`/
  `hold_days` non-blank **96.4 %**, `symbol` 95.3 %, `side` 93.7 %, `cost_bps_rt` 93.6 %, `exit_reason`
  92.5 %, `tier` 92.2 %, `entry_px`/`exit_px` 94.8 %, `net_pct` **100 %**. `tp` is populated for 9 rows
  and `sl` for 2,011 — brackets are almost never recorded on closed trades.
- **Resolution at S1** (`timestamp_view`, hub-published): `intraday_trades` **2,579**,
  `date_only_trades` **59,967**, `unknown_trades` **2,106** of 64,652; `strategies_with_intraday` **14**
  of 242. So a real observed open/close *time* in EST exists for 4.0 % of trades and 5.8 % of rows.
- **Per-row stamp quality at S2** (mutually exclusive, sums to 252): `date_only` 139 (55.2 %), `none` 80
  (31.7 %), `unknown` 19 (7.5 %), `intraday` **9 (3.6 %)**, `mixed` 5 (2.0 %).
- **The convention is stated on the page** (Audit tab, [`tools/strategy_hub.py:2258`](tools/strategy_hub.py:2258)):
  *"Daily-bar trades (equities, ETFs, FX, futures, bonds) are modeled at US market close (4:00 PM ET).
  Crypto trades use UTC. Intraday-clock trades carry their exchange-native timestamp. No timezone
  conversion is applied across asset classes."* This is the correct disclosure, and it is in the right
  place — but it is 3 tabs away from the table the timestamps belong to. The drilldown does carry a
  `closed-trade stamps` line (`intraday clock N / date-only daily bars N / unparsed N`), which is good.
- The Forward tab's stamp-quality filter is the best instance of this honesty on the site: *all (57,779) /
  intraday clock (996) / date-only daily bars (54,677) / no parseable stamp (2,106)* at the snapshot where
  those were 57,779 total.

**Bottom line for a human auditor:** you can sort every closed trade by EST open and close time, and for
the 4 % measured intraday those times are real. For the other 96 % the EST column is a modelling
convention, and the hub says so — the gap is that a *reader* has to go find that admission three tabs
away from the number it qualifies.

## 7. Is P/L realized or unrealized?

Also answered on the page, and also in the wrong place relative to the numbers it governs.

- **Closed trades: realized, after cost.** Printed convention: *"All trade-level P/L in `evidence.trades[]`
  is REALIZED (closed positions only). `net_pct = (exit_px - entry_px) / entry_px * side_multiplier -
  cost_bps_rt/10000`. Unrealized (open) positions are tracked separately in Live Signals, not in the trade
  ledger. `gross_pct` is the pre-cost return; `net_pct` is after round-trip cost."* The Library's
  `gross → net` column and the drilldown's `gross vs net` line (with cost drag in bps, plus the useful
  editorial "the rule already loses money GROSS, so slippage is not the cause" / "positive gross, negative
  net: cost alone kills it") make the realized-net basis visible per row.
- **Unrealized: exactly one home.** `live_signals_panel()` ([`tools/strategy_hub.py:2424-2476`](tools/strategy_hub.py:2424))
  reads `research/hermes_edge_lab/forward_state.json` and prints `unrealized net`, using
  `unrealized_pct_net` when present, else deriving `(last/px - 1) * 100 * side`, else "pending first mark".
  At S1 it showed **6 open positions** with marks (CL=F −6.63 %, NG=F +10.79 %, NG=F +3.23 %, DOGE-USD
  −7.01 %, VXX +6.51 %, N07 SPY +0.45 %) and 1 closed forward trade.
- **The gap:** the Library drilldown's open-pick block
  (`open_pick` → `symbol side @ entry_px (entry_ts)` + TP/SL as price or %) has **no mark, no valuation
  date, and no unrealized figure**. The `open_picks` payload itself has no mark-to-market field (keys:
  `agent, asset_class, code_path, entry_et, entry_px, entry_ts, expires_ts, row, row_id, side, sl, sl_pct,
  symbol, tp, tp_pct`). So the row most likely to have an open position is the row that cannot tell you
  what that position is currently worth.
- **No aggregate P/L anywhere.** There is no realized total, no unrealized total, and no "net % per trade ×
  n = what this would have been worth" figure on the page. The units are explicit and repeated — the
  drilldown's `what the % is` line says "net % per CLOSED TRADE (not hourly, not annualised): n round trips
  over D days, first to last, X/yr, median hold Y d" — which prevents the worst misreading, but a reader
  wanting a dollar-level view has to build it from `trade_log.csv`.

## 8. What already fixes the payload problem

Built this session and verified by me: [`tools/hub_ledger_export.py`](tools/hub_ledger_export.py:1) writes
**per-row ledger sidecars** — 172 CSVs plus `manifest.json` under
[`docs/strategy_hub/ledgers/`](docs/strategy_hub/ledgers:1), 14 MB, containing **all 66,395 trades**, each
file hash-pinned to snapshot S2. That is the artifact the drilldown should fetch on click, replacing the
inline 5-trade sample. Direction of travel: page weight falls from 2.45 MB toward the ~0.6 MB of actual
chrome + table skeleton, and the reader gets 100 % of the ledger instead of 0.03 % of it.

## 9. Recommended patch for the hub owner (not applied by me)

Ordered by value-per-line. `tools/strategy_hub.py` is shared and hot-edited; I am leaving the diff to the
owner. Everything below is presentation-only — no ladder, status or statistic changes.

1. **Hoist and two-level the TOC.** Emit `<details class="toc">` once, immediately after `__ERR__` and
   before the first panel, so it renders for every tab. Generate the second level from the same loop that
   already knows each panel's sections, and put an `id` on every h3/summary while doing it. Cost: one
   registry of `(tab, section, title)` the renderer already has implicitly.
2. **Name `tp-forward2`.** Add `<h3 id="openpicks">Open picks and the newest closed trades — with ET
   stamps</h3>` at its top and a TOC line, or merge it into `tp-forward`. An unnamed panel that holds the
   only dual-UTC/EST pick table should not be reachable only by tab-map accident.
3. **Reconcile the two open-pick tables.** One sentence under each: Forward's OPEN table = rows carrying a
   declared bracket (1 at S1); Live Signals = `forward_state.json` (6 at S1). Then add `mark` and
   `unrealized_pct_net` to `open_picks` and show them in the drilldown's `open pick` line, with the mark's
   as-of date.
4. **Replace inline `last_trades` with a sidecar fetch.** Point the drilldown at
   `ledgers/<row_id>.csv` (and a `ledgers/<row_id>.json` if a table render is wanted), driven by
   `ledgers/manifest.json`. Keep a 5-trade preview if desired; drop the other 47 keys from `data-detail`
   into the same fetch. Expected: 75.2 % of the page's bytes leave the initial payload.
5. **Move the three conventions next to the numbers they govern.** The timestamp-resolution,
   timezone-convention and P/L-convention lines currently live in the Audit tab. Repeat the *short* form at
   the top of the Library table and in the drilldown header, e.g. `P/L: realized, net of cost;
   4.0 % of trades carry an intraday clock; daily bars modelled at 16:00 ET`.
6. **Label the t column with its basis per row.** The reconciliation found 17 rows whose published t is
   iid-only while the column header says "(per strategy)" and the drilldown says "clustered vs trade-level",
   15 of them inside `MATCH`. Publish the basis the number was computed on, in the cell.
7. **Make `win_rate` unit-explicit.** 10 of 18 DRIFT rows are win-rate-only disagreements caused by mixed
   fraction/percent publication. Pick one (percent, with `%`) and re-emit.
8. **Refuse `NO_LEDGER` claims at ingest.** 19 rows publish a trade count with zero rows behind it,
   16,758 claimed trades. The hub already rejects synthetic data on principle ("a number that cannot be
   re-derived from real bars is not a number") — the same rule should demote a row whose ledger is absent
   rather than leaving it on the board with a positive mean.
9. **Fix `stamp_kind=unknown` at write time.** 2,106 trades (and 19 rows) lose their dates in the log,
   which is what collapses `n_clusters` to 1 and silently invalidates the clustered t the hub publishes for
   those rows. If a date cannot be recovered, the row's t should be published as not-clusterable rather
   than as a clustered statistic.

## 10. Ranked list of what is missing (for provability, not presentation)

1. **Declared universe per row** — 176 of 252 rows have none (30.2 % have one). Without it a re-run cannot
   know which symbols the rule saw, and survivorship cannot be ruled out.
2. **Ledgers for the 19 `NO_LEDGER` rows** — 16,758 claimed trades with no records. Until they exist,
   those rows are prose with a number attached.
3. **Per-rule entry points in the shared measurement scripts** — 159 of 222 rows share a script whose only
   runnable option is a whole-registry `--check`; there is no way to invoke "re-measure row X".
4. **Recoverable dates for the 2,106 `stamp_kind=unknown` trades** — this is what breaks clustered t on 7
   rows, i.e. it costs statistical honesty, not just tidiness.
5. **A mark-to-market field on open picks** — no unrealized P/L anywhere near the Library.
6. **Recorded TP/SL on closed trades** — `tp` on 9 rows, `sl` on 2,011 of 57,779. Brackets cannot be
   audited retroactively, and `bracket_ok` is therefore mostly unpopulated.
7. **Forward entries that pre-date their own pre-registration** — 6 real pre-registrations exist in
   `prereg_forward.json` (2026-12-03T20:30Z / 12-04T12:00Z), all at n=0; of the 6 open positions only N07
   carries `forward_entry:true` with an `opened_at`; the other 5 are labelled "carried from the replay",
   i.e. they predate any pre-registration. All 472 `forward_observations` records have
   `created_at >= opened_at`, so none pre-date entry — good, but that also means none of them constitute
   a registered prediction.
8. **A cost model that is declared per row** — 42 of 252 rows declare no `cost_bps_rt`, and net % is
   cost-dependent by definition.
9. **A stable window declaration** — 45 rows declare no window, so "same window" comparisons against a
   benchmark cannot be reconstructed later.
10. **A published-basis label on every statistic** — n_clusters/design effect/t basis are where 7 of 18
    DRIFT live; a reader cannot currently tell which basis a displayed t was computed on.

## 11. Reproduce everything in this document

```bash
# pin the snapshot first — the hub regenerates every ~3 minutes
cp docs/strategy_hub/strategies_hub.json /tmp/rec_hub.json
cp docs/strategy_hub/trade_log.csv /tmp/rec_log.csv
sha256sum /tmp/rec_hub.json /tmp/rec_log.csv | cut -c1-16   # S2: ff6414253d29f68a  fb47a60ac45baa10

# full-population reconciliation against the pinned copy (--no-sidecars = no writes at all)
python3 -m tools.hub_ledger_export --hub /tmp/rec_hub.json --csv /tmp/rec_log.csv --top 10 --no-sidecars

# canary against the live hub files; exit 2 = drift and/or claims with no ledger
python3 -m tools.hub_ledger_export --check --no-sidecars; echo "exit=$?"   # 0 clean, 2 canary fired

# regenerate the per-row ledger sidecars (drop --no-sidecars; writes docs/strategy_hub/ledgers/)
python3 -m tools.hub_ledger_export

# code-availability census (class A / B / C)
python3 research/hub_replicability/check_replicability.py --quiet

# page anatomy: panels and byte weights
python3 - <<'PY'
import re, os
b = open("docs/strategy_hub/strategies.html", encoding="utf-8", errors="replace").read()
p = [(m.group(1), m.start()) for m in re.finditer(r'<div class="tp" id="(tp-[a-z0-9]+)"', b)]
ends = [x[1] for x in p] + [len(b)]
for i, (pid, st) in enumerate(p):
    print(pid, ends[i+1]-st, "%.1f%%" % ((ends[i+1]-st)/len(b)*100))
print("page bytes", len(b))
PY

# tests
python3 -m pytest tests/test_hub_ledger_export.py -q   # 36 passed
python3 -m pytest tests/test_hub_pick_audit.py -q      # 42 passed
```

## 12. Related documents

- [`updates/2026-12-05-hub-ledger-reconciliation.md`](updates/2026-12-05-hub-ledger-reconciliation.md:1) —
  the reconciliation tool's own doc: verdict census, top offenders with published-vs-re-derived numbers
  side by side, flag census, honest limits.
- [`updates/2026-12-05-hub-pick-audit-ladder-census-and-feed-audit.md`](updates/2026-12-05-hub-pick-audit-ladder-census-and-feed-audit.md:1)
  — the ladder census, the PENNY/MEMECOIN/OPTIONS feed audit, and the status-vs-ladder contradictions.
- [`research/bond_forex_benchmark_challenge_2026-12-04.md`](research/bond_forex_benchmark_challenge_2026-12-04.md:1)
  — the benchmark challenge: whether anything beats our own leaders, and whether BOND/FOREX are eliminated
  or just badly fed.
- [`notes/zoo-hub-audit/strategies-html-integration-2026-12-05.md`](notes/zoo-hub-audit/strategies-html-integration-2026-12-05.md:1)
  — the pick-audit → #overview integration note already retained on COMS.
