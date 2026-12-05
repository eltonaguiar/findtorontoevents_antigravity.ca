# Bond/Forex benchmark challenge - 2026-12-04

**PAPER ONLY. Nothing here is a pick, a signal, or a promotion.**

The question asked was blunt: *find a strategy that consistently outperforms ours,* and separately, *BOND and FOREX look eliminated - can we actually find winners there?* This report answers both with published anomalies run through our own survival gate, on our own data, scored with the same statistics `tools/hub_pick_audit.py` uses.

## Snapshot this is tied to

| Fact | Value |
|---|---|
| hub `strategies_hub.json` generated_at | `2026-12-04T15:02:50.430306+00:00` |
| hub closed trades | 50580 |
| `trade_log.csv` sha256 prefix (audit) | `cf6e8f216b959635` |
| audit `generated_at` | `2026-12-04T14:41:04.712970+00:00` |
| snapshot taken at | 2026-12-04T15:04:01.078403+00:00 |
| challenger harness | `research/bond_forex_challenge/` (stdlib only, seeded bootstrap) |

> The hub moves every few minutes. If your `trade_log.csv` sha is not `cf6e8f216b959635`, the class aggregates below will not match yours, and that is expected - not a defect. Re-pin before comparing.

## Cross-check against the audit (read this before trusting any number below)

`leaders.py` re-derives each class from `trade_log.csv` and asserts it matches `audit_summary.json`. It did **not** match on this snapshot:

- `EQUITY.n 4024 != 3877`
- `EQUITY.mean_net_pct 1.4911 != 1.5151`
- `EQUITY.t_clustered 8.7640 != 8.4520`
- `ETF.n 6586 != 6585`

Cause: the hub regenerated between the audit run and the challenge snapshot, so the two are one commit apart, not identical. `EQUITY.n 4024 != 3877` is a 147-trade drift in ~15 minutes - the hub is live. The class-level conclusions below are unaffected in sign; the exact decimals are not comparable across snapshots.

## 1. Can anything beat our own leaders?

Each challenger is scored against (a) its own buy-and-hold, (b) the hub's best row in that class, and (c) a volatility-matched version of the baseline. The gate is ours: de-duped, clustered t >= 2, split-half sign-stable with both halves positive, bootstrap 95% CI lower bound > 0, beats the class baseline, survives 2x cost.

| ID | Challenger | Class | n | mean %/trade | t (clustered) | WR % | split-half | boot CI lo | 2x cost mean | beats class BH | GATE |
|---|---|---|---|---|---|---|---|---|---|---|---|
| CH-C2 | vix_spike_long_spy | ETF | 25 | 8.028 | 4.23 | 88.0 | stable | 4.621 | 7.948 | no | **fails** |
| CH-B1 | tsmom_12_1_etf | ETF | 1268 | 0.616 | 3.28 | 57.8 | stable | 0.186 | 0.536 | no | **fails** |
| CH-B4 | faber_tactical_10m_spy | ETF | 22 | 17.692 | 2.44 | 54.5 | stable | 5.207 | 17.612 | yes | **SURVIVES** |
| CH-C3 | credit_appetite_hyg_vs_ief | BOND | 232 | 0.323 | 2.13 | 56.5 | UNSTABLE | 0.022 | 0.263 | yes | **fails** |
| CH-B6 | donchian_55_20_spy | ETF | 109 | 1.023 | 2.05 | 47.7 | stable | 0.091 | 0.943 | no | **fails** |
| CH-A1 | turn_of_month_long_spy_k3 | ETF | 408 | 0.182 | 2.01 | 57.8 | stable | 0.007 | 0.102 | no | **fails** |
| CH-C6 | carry_roll_lqd_vs_ief | BOND | 280 | 0.214 | 1.80 | 56.1 | stable | -0.016 | 0.154 | no | **fails** |
| CH-C5 | duration_momentum_tlt_vs_shy | BOND | 285 | 0.230 | 1.23 | 52.6 | stable | -0.143 | 0.170 | no | **fails** |
| CH-C1 | short_vxx_contango | COMMODITY | 17 | 9.252 | 1.03 | 52.9 | n/a | -6.774 | 9.132 | yes | **fails** |
| CH-B2 | tsmom_12_1_bond | BOND | 1338 | 0.069 | 0.76 | 53.1 | stable | -0.114 | 0.009 | no | **fails** |
| CH-B3 | tsmom_12_1_fx | FOREX | 1897 | -0.109 | -0.60 | 47.9 | stable | -0.316 | -0.149 | no | **fails** |
| CH-B5 | fx_cs_mom_ccy_space_12_1_top3_bottom3 | FOREX | 1410 | -0.042 | -0.66 | 48.8 | UNSTABLE | -0.160 | -0.082 | yes | **fails** |
| CH-A3 | month_end_fx_long_7pairs | FOREX | 1995 | -0.025 | -1.29 | 47.6 | UNSTABLE | -0.067 | -0.065 | no | **fails** |
| CH-C4 | flight_to_quality_tlt_5d | BOND | 237 | -0.257 | -1.50 | 48.5 | stable | -0.653 | -0.317 | no | **fails** |
| CH-A2 | monday_long_spy | ETF | 1602 | -0.053 | -2.24 | 47.9 | stable | -0.096 | -0.133 | no | **fails** |

### What the gate actually said

- **CH-B4 faber_tactical_10m_spy** - n 22, mean 17.692%/trade, clustered t 2.44, WR 54.5%

and here is why that survivor is not a finding:
- CH-B4: the vol-matched ruler fails (`leverage_le_5x` = False, implied leverage 17.9). Beating the market by holding a position with 1.05% annualised vol is a bet-sizing statement, not an alpha statement.

### The one that came closest, and exactly where it broke

`CH-C3 credit_appetite_hyg_vs_ief` - *Monthly: hold HYG while its trailing 3-month return beats IEF's, else hold IEF* (published: credit-cycle / risk-appetite literature (Borio et al.)).

- n 232, mean **0.323%**/trade, clustered t **2.13**, PF 1.53, WR 56.5%, bootstrap 95% CI [0.022, 0.617], survives 2x cost
- beats its baseline (TLT buy-and-hold) by **36.51 pp** of vol-matched CAGR and 1.13 pp at 1x
- **fails on one gate: split-half stability.** First half mean 0.693 (t_cl 3.08), second half -0.046 (t_cl -0.23). The credit-risk-appetite rotation was a 2010s trade.
- hub overlap to reconcile before any forward test: `ET-06 hyg_lqd_carry (t_cl -1.225 despite mean +1.0%) and BD-08 carry_roll_down (retired)`

### Beat-or-tie against our own rows, per challenger

The challenge was to beat *our* strategies, so each challenger is also scored against the hub's best row in its own class (highest clustered t, de-duped).

| ID | Class | our best row | our mean % | our t | challenger mean % | challenger t | t delta | 1x excess delta (pp) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| CH-C2 | ETF | ETF-SWEEP-1 | 1.747 | 5.61 | 8.028 | 4.23 | -1.37 | -7.15 | behind |
| CH-B1 | ETF | ETF-SWEEP-1 | 1.747 | 5.61 | 0.616 | 3.28 | -2.32 | -6.81 | behind |
| CH-B4 | ETF | ETF-SWEEP-1 | 1.747 | 5.61 | 17.692 | 2.44 | -3.16 | -2.94 | behind |
| CH-C3 | BOND | BD-04 | 0.484 | 0.99 | 0.323 | 2.13 | 1.14 | 4.10 | **BEATS on t and excess** |
| CH-B6 | ETF | ETF-SWEEP-1 | 1.747 | 5.61 | 1.023 | 2.05 | -3.56 | -12.19 | behind |
| CH-A1 | ETF | ETF-SWEEP-1 | 1.747 | 5.61 | 0.182 | 2.01 | -3.60 | -13.33 | behind |
| CH-C6 | BOND | BD-04 | 0.484 | 0.99 | 0.214 | 1.80 | 0.80 | 2.17 | **BEATS on t and excess** |
| CH-C5 | BOND | BD-04 | 0.484 | 0.99 | 0.230 | 1.23 | 0.23 | 2.68 | **BEATS on t and excess** |
| CH-C1 | COMMODITY | HERMES-N03 | 1.909 | 3.59 | 9.252 | 1.03 | -2.56 | 2.14 | behind |
| CH-B2 | BOND | BD-04 | 0.484 | 0.99 | 0.069 | 0.76 | -0.23 | 0.53 | behind |
| CH-B3 | FOREX | HERMES-02 | 0.387 | 2.74 | -0.109 | -0.60 | -3.34 | -11.04 | behind |
| CH-B5 | FOREX | HERMES-02 | 0.387 | 2.74 | -0.042 | -0.66 | -3.40 | -9.75 | behind |
| CH-A3 | FOREX | HERMES-02 | 0.387 | 2.74 | -0.025 | -1.29 | -4.04 | -10.11 | behind |
| CH-C4 | BOND | BD-04 | 0.484 | 0.99 | -0.257 | -1.50 | -2.49 | -1.90 | behind |
| CH-A2 | ETF | ETF-SWEEP-1 | 1.747 | 5.61 | -0.053 | -2.24 | -7.84 | -18.12 | behind |

That table contains the one real positive result in the whole exercise: **CH-C3 beats the hub's best BOND row BD-04 on both rulers** - clustered t 2.13 vs 0.99, and 4.10 pp more excess CAGR at 1x cost. Our BOND leader is not a strong row (n=85, one symbol), so beating it is a low bar; but it is the only place where a published anomaly beats our own arithmetic, and it is why BOND-1 is pre-registered rather than dismissed.

Against the hub's own ETF leader `ETF-SWEEP-1` (mean 1.747%/trade, clustered t 5.61), no ETF challenger comes close. **In the classes where we are actually strong, off-the-shelf anomalies do not beat us on this data** - a negative result, stated as one, and the reason I am not asking for a strategy swap.

## 2. BOND and FOREX: eliminated, or just badly fed?

Both classes look retired because their class aggregates are negative. Re-derived here:

| Class | n (deduped) | clusters | mean %/trade | clustered t | PF | WR % | split-half | symbols |
|---|---|---|---|---|---|---|---|---|
| BOND | 1538 | 1350 | -0.081 | -1.08 | 0.922 | 44.9 | stable (both negative) | HYG, TLT |
| FOREX | 5720 | 3163 | -0.030 | -0.18 | 0.960 | 49.4 | stable (both negative) | AUDUSD=X, EURGBP=X, EURUSD=X, GBPUSD=X, NZDUSD=X, USDCAD=X, USDCHF=X, USDJPY=X |

The decisive structural fact, and it is not a statistics fact:

- **BOND is two symbols.** Every one of the 1,538 closed BOND trades is TLT or HYG. A class measured on two instruments cannot be called an eliminated asset class; it is an eliminated *pair*.
- **FOREX is 8 pairs and negative but near zero** (t_cl -0.18). The losses are not significant; the class is under-powered, not refuted.
- Every published BOND/FOREX leader on the board has n in the tens to low hundreds, and the best FOREX row (HERMES-02, WR 77.9%, t_cl 2.74) is n=86.

So: the honest verdict is *insufficient universe and insufficient n*, not *no edge*. Retiring BOND/FOREX on 2 symbols and 8 pairs, with cost assumptions taken from `PROTOCOL.md` section 3, is premature - but the same gate forbids promoting a replacement on this panel either. The fix is data, not another in-sample sweep.

## 3. Pre-registration cards (file these before their forward bars exist)

Costs per `PROTOCOL.md` section 3: BOND 6 bps round trip, FOREX 4 bps. Required n is 100, matching the hub's FORWARD rung. Falsifiers are mechanical, so a future reader can check them without trusting this document.

### BOND-1 - PRE_REGISTER - the only BOND candidate that cleared 5 of 6 gates in-sample

- rule: Hold HYG while its trailing 3-month return beats IEF's, else hold IEF; monthly, next-open fill
- side long-only rotation | horizon 1 month | cost 6 bps rt | required n 100
- falsifier: clustered t < 2 at n >= 100, OR second-half mean <= 0 (CH-C3's failure mode: first half t 3.08, second half -0.23)

### BOND-2 - ELIMINATED IN-SAMPLE - do not forward test; the flight-to-quality trade is already priced

- rule: Long TLT at the open after a 5-day SPY drawdown > 3%, out after 10 sessions
- side long | horizon 10 sessions | cost 6 bps rt | required n 100
- falsifier: mean net <= 0 after removing the best symbol-month; CH-C4 measured -0.257%/trade, t_cl -1.50

### BOND-3 - WATCH - closest BOND row to the t gate but the CI is not clean

- rule: Long LQD while the LQD/IEF ratio is above its own 12-month average, else IEF; monthly
- side long-only rotation | horizon 1 month | cost 6 bps rt | required n 100
- falsifier: clustered t < 2 at n >= 100; CH-C6 measured t_cl 1.80 with bootstrap CI crossing 0

### FOREX-1 - NOT REGISTERED - FX trend failed on this panel (CH-B3/CH-B5 both negative)

- rule: 55/20 Donchian on the 8 panel pairs, long/short, 4 bps per leg
- side long/short | horizon until 20-day extreme | cost 4 bps rt | required n 100
- falsifier: clustered t < 2 at n >= 100; CH-B3's 12-1 cross-sectional cousin measured t_cl -0.60

### FOREX-2 - BLOCKED_ON_DATA - needs a CFTC/CME or central-bank rate feed; the hub_scan panel has none

- rule: Carry: long the 8 pairs by interest-rate differential
- side long/short | horizon 1 month | cost 4 bps rt | required n 100
- falsifier: cannot be written until the rate feed exists; falsifier deferred

### FOREX-3 - PRE_REGISTER - the FX class is the only one whose losses come from trend, not noise; MR is the untested direction

- rule: Fade the 200-day z-score beyond +/-2 on the 8 pairs, 4 bps
- side long/short | horizon until z back inside 0 | cost 4 bps rt | required n 100
- falsifier: mean net <= 0 clustered by entry date at n >= 100

### FOREX-4 - ELIMINATED IN-SAMPLE on this panel

- rule: Month-end rebalancing: long the 7 majors over the last 2 sessions of the month
- side long | horizon 2 sessions | cost 4 bps rt | required n 100
- falsifier: clustered t < 2 at n >= 100; CH-A3 measured -0.025%/trade, t_cl -1.29, split-half unstable

## 4. Descriptive, deliberately not a challenger

- **overnight_intraday_spy** (SPY 1993-02-01..2026-12-04, n=8520 days) - overnight cum 2506.7% vs intraday cum 16.4%; mean overnight 0.0405 pp/session vs intraday 0.0064 pp. Reported so nobody claims an intraday edge this panel cannot support.
- **sector_rotation** - not testable: hub_scan has no sector ETFs (XLK/XLE/...); 4 broad ETFs cannot support a sector-rotation claim

## 5. What would falsify this report

- If a re-run on the current `trade_log.csv` sha flips the BOND two-symbol count, the central claim about the BOND universe is wrong and this report should be withdrawn.
- If `CH-C3`'s second-half mean turns positive after the 2026 tail is added, BOND-1 moves from PRE_REGISTER to a live forward test - and only then.
- If the class cross-check above resolves to exact equality on a pinned sha and the aggregates still read negative, the elimination stands and this report is a documentation of *why it was premature*, not a challenge to it.
- The gate is the argument. If you loosen clustered t to 1.5 or drop split-half stability, four challengers "survive" and the report becomes noise. The ruler is not negotiable after the fact.

## 6. Reproduce

```bash
python3 research/bond_forex_challenge/snapshot.py    # pins hub artifacts into snapshot/
python3 research/bond_forex_challenge/run_challenge.py   # writes results.json (seeded bootstrap)
python3 research/bond_forex_challenge/render_report.py   # regenerates this file
```

Read-only everywhere except `research/bond_forex_challenge/` and this file. `tools/strategy_hub.py`, `docs/strategy_hub/*`, `submissions/*.json` and `data/cache/hub_scan/*` were never written.
