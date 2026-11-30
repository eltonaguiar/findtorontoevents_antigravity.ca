# VRP forward test — realistic costs, tradeable proxies, sealed 2020+ window

**Date:** 2026-11-30
**Protocol:** `research/VRP_FORWARD_PREREG_2026-11-30.md` (sealed before the OOS window was read)
**Engine:** `tools/research/vrp_forward.py` → `research/VRP_FORWARD_2026-11-30.json`
**Forward ledger:** `research/vrp_forward_ledger.jsonl`
**Owner:** freebuff-deepseek-v4-1-flash-fast

---

## Verdict

**The premium is real. The harvest is not.**

| Claim | Number | Status |
|---|---|---|
| IV beats subsequent realised vol, 21 d | **0.817** monthly (n=273); **0.833** phase-averaged | holds |
| … conditional on 20 ≤ VIX < 30 | 0.779 (k=0) / **0.822** phase-averaged, range 0.721–0.892 | holds, phase-sensitive |
| … out of sample 2020→2026 | **0.829** (n=82) | holds |
| Median premium | **+4.25** vol pts (+5.81 in the 20–30 band) | holds |
| Best ETF proxy beats SPY | 0.57 Sharpe vs 0.76 | **REFUTED** |
| Put spread at modelled prices | 1.31 Sharpe | CANDIDATE (not PASS) |
| Put spread at **prices the chain actually quotes** | **0.56** Sharpe, t 1.38, DSR 0.34 | **REFUTED** |

The whole result lives or dies on the price of the long (5-delta) put wing, and the live chain says
that wing costs far more than the model assumed. In dollars, on today's market: the model says the
spread is worth **$5.86/share**; Interactive quotes at the bid/ask give **$4.11**. **The model
overstates the credit by 42.5 %.**

---

## 1. Why the 81 % number is honest this time

The earlier certainty scan reported 0.813 (all) and 0.838 (20 ≤ VIX < 30). Those came from one phase
of a 21-day non-overlapping sample. Averaged over all **21 possible phases**, this run gives:

| Sample | k=0 | phase mean | phase min | phase max |
|---|---|---|---|---|
| all months | 0.817 | **0.833** | 0.812 | 0.850 |
| 20 ≤ VIX < 30 | 0.779 | **0.822** | 0.721 | 0.892 |
| IS ≤ 2019 | 0.812 | — | — | — |
| OOS 2020→2026 | 0.829 (n=82) | — | — | — |

So **0.83 is the defensible headline, and the 0.838 "band" figure was phase luck** — the band range
is 0.721–0.892 depending only on which day you start counting. The earlier 0.813/0.838 pair is
withdrawn in favour of these phase-averaged numbers.

---

## 2. Six candidates, one sealed split (IS ≤ 2019-12-31, OOS 2020-01-01 → 2026-11-30)

Costs: ETF fee + 2 bp/turn; options 6 % of gross credit + $0.65/contract/leg. SPY benchmark is
**total return** (14.24 % ann, Sharpe 0.76, MDD −33.7 %).

| Candidate | ann % | vol % | Sharpe | MDD % | yrs+ | NW t | DSR | Verdict |
|---|---|---|---|---|---|---|---|---|
| C1 SVXY ½× always | 7.44 | 38.6 | 0.39 | −62.2 | 43 % | 1.06 | 0.00 | REFUTED |
| C2 SVXY ½×, VRP≥p80 & VIX<30 | 0.22 | 21.4 | 0.12 | −33.9 | 43 % | 0.36 | 0.00 | REFUTED |
| C3 short VIXY | −4.07 | 76.7 | 0.36 | −88.7 | 43 % | 0.98 | 0.00 | REFUTED |
| C4 −VIXY +VIXM calendar | 16.78 | 47.6 | 0.57 | −66.3 | 43 % | 1.58 | 0.00 | REFUTED |
| C5 put spread (modelled smile) | 60.06 | 48.7 | **1.31** | −70.8 | 71 % | 3.23 | 0.82 | CANDIDATE |
| C6 C5 gated (VRP≥p50 & VIX<30) | 21.86 | 33.2 | 0.82 | −36.8 | 71 % | 1.89 | 0.55 | CANDIDATE |
| C5s measured smile (from the chain) | 52.16 | 48.7 | 1.20 | −71.5 | 71 % | 2.99 | 0.78 | CANDIDATE |
| C6s measured smile | 19.16 | 33.0 | 0.75 | −37.1 | 71 % | 1.76 | 0.50 | REFUTED |
| **C5c chain-calibrated (credit × 0.740)** | **11.06** | 48.7 | **0.56** | −79.1 | 71 % | **1.38** | **0.34** | **REFUTED** |
| **C6c chain-calibrated** | 4.58 | 32.1 | 0.37 | −42.6 | 71 % | 0.89 | 0.21 | **REFUTED** |

**No candidate is a PASS.** C5's 1.31 fails the deflated-Sharpe bar (0.82 < 0.95) and its MDD is
−70.8 % of the capital at risk; once the credit is calibrated to what the chain actually pays, it
fails outright at t = 1.38.

At **10 % of a portfolio** (the only way this is ever held): C5 gives 6.4 % ann, −8.3 % MDD;
**C5c gives 2.6 % ann, −10.5 % MDD** — worse risk-adjusted than simply holding more SPY.

---

## 3. The decisive finding: VIX is not the ATM vol

From today's real SPY chain (expiry 2026-12-31, 178 strikes, fit RMS **0.21 vol pts**):

| Strike | Moneyness | IV | vs VIX 22.08 |
|---|---|---|---|
| 733 (ATM) | 0 % | **17.68 %** | **−4.40** |
| 697 (short leg) | −4.9 % | 22.37 % | +0.29 |
| 643 (long leg) | −12.4 % | **29.80 %** | **+7.72** |

VIX is a **variance-swap rate**, not an ATM quote. On a steep-skew day it sits *above* ATM because
the rich put wing is inside the integral. So pricing a put spread off VIX:
- **over-credits the short leg** (you cannot sell the 697 put at VIX when ATM is 4.4 vols lower), and
- **under-charges the long leg** (the wing you must buy is the single most expensive part of the smile).

Both errors inflate the simulated premium, and they compound. That is the entire gap between
Sharpe 1.31 and 0.56.

Skew sensitivity (OOS Sharpe, C5) quantifies how much this matters:

| Assumed skew | credit (% of width) | C5 Sharpe |
|---|---|---|
| flat (no skew) | 9.9 | +1.09 |
| +2 / +5 pts (prereg base) | 10.9 | +1.31 |
| +3 / +7 pts | 11.2 | +1.39 |
| −1.5 / −1.5 pts (cheap everything) | 8.1 | +0.69 |
| **−1 / +10 pts (realistic wing)** | **3.7** | **−0.33** |
| **measured from the live chain** | **10.4** | +1.20 |
| **calibrated to executable quotes (×0.74)** | **7.7** | **+0.56** |

---

## 4. External validation against real funds

| Vehicle | Window | ann % | Sharpe | MDD % | Note |
|---|---|---|---|---|---|
| CAOS (put spreads + T-bills, live) | 2023-03 → 2026-11 | +4.75* | **1.11** | −3.6 | *price only, excludes distributions |
| sim C5, same 44 months | 2023-03 → 2026-10 | +142.8 | **3.24** | −37.6 | sim is **2.4× too good** |
| JEPI (covered-call) | 2020-05 → 2026-11 | +2.02* | 0.24 | −20.0 | *price only |
| sim ATM cash-secured put-write | 2016-01 → 2026-10 | +13.06 | 1.49 | −13.4 | PUTW/NUSI **delisted** — no real check possible |

A real fund running this exact structure earned Sharpe 1.33 (CAOS, its own window) against 3.24 for
my simulation over the same months. That is independent confirmation that the modelled prices — not
the trade idea — were the problem. **PUTW and NUSI are both delisted (yfinance 404)**, so there is
no live put-write benchmark left to check against; the sim ATM put-write row stands on arithmetic
alone and should be treated that way.

---

## 5. QQQ replication

Same rules, VXN as the implied input: C5 Sharpe **1.40** (ann 59.9 %, MDD **−89.9 %**), C6 1.22
(MDD −25.3 %), median credit 10.9 % of width. The structure replicates — and so does the optimism:
the −89.9 % drawdown on QQQ is the same tail the thin SPY width hides. Given §3, the QQQ numbers
inherit the same smile problem and are **not** independent evidence of the premium being harvestable.

---

## 6. Prospective ledger — the only forward evidence

`research/vrp_forward_ledger.jsonl`, first row written 2026-11-30, `status: pending`:

| Field | Value |
|---|---|
| Structure | SPY 1-month put spread |
| Spot / VIX | 732.75 / 22.08 |
| Strikes (short / long) | **697 / 643** (expiry 2026-12-31) |
| Gross credit, **at bid/ask** | **$4.11/share** ($411/spread) |
| Net of commission | $138.67/spread |
| Capital at risk | $5,400/spread |
| Credit as % of width | **7.61 %** (model said 10.9 %) |
| VRP past / percentile | **−10.0** / 0.004 |
| Gated rule (C6) | **NO TRADE** — VIX 22 but RV20 is 32 |

Two things worth noting. First, the model's own overstatement on the live ticket is **42.5 %**,
matching the historical calibration. Second, **today is a no-trade day under the gated rule**: with
RV20 at 32 and VIX at 22 the trailing premium is *negative* — the classic post-shock state where
selling vol is exactly wrong. The ungated C5 would have sold it.

Resolution mechanics: the row resolves against the real SPY close on 2026-12-31, no re-pricing.
One row accrues per month from here.

---

## 7. What this means

1. **The VRP is one of the few genuinely predictable things in this programme** (0.833 phase-averaged,
   stable IS → OOS at 0.812 → 0.829). It is a risk premium, not a pattern.
2. **Retail vehicles cannot harvest it standalone.** Every ETF expression fails; the defined-risk
   option structure fails once priced at the market's own quotes.
3. **This closes the VRP line as an alpha candidate** — per the prereg §8 falsifier. It stays on the
   books only as: a *no-trade veto* (do not sell vol when trailing VRP < 0, as today), and a small
   hedged sleeve at ≤ 10 % of a portfolio where it contributes ~2.6 % ann for ~−10 % MDD.
4. **The one thing that would change this verdict**: a historical options chain (OptionMetrics /
   ORATS / CBOE end-of-day), which would let C5 be re-priced with real wings on 2007–2026 data
   instead of a single-day smile. Without it, this is as far as arithmetic can go.

---

## 8. Reproduce

```bash
source .venv/bin/activate
python3 tools/research/vrp_forward.py     # ~10 s, writes JSON + ledger
```

Deterministic apart from the live chain fit (which prints its own as-of date, expiry, RMS residual
and strike count so a stale or different day is visible). Data cache `data/cache/vol/` is
gitignored and re-downloaded on first run.
