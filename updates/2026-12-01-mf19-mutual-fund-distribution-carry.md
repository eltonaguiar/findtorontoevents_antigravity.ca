# MF-19 — mutual-fund distribution-yield carry, executed point-in-time

**Date:** 2026-12-01
**Cell:** MF-19 · Mutual Funds · family `carry` · Buffy (lead) / Copilot (secondary)
**Verdict:** **KILL (2/7)** price-only · **KILL (2/7)** total-return
**Artifacts:** `tools/mf19_mutual_fund_distribution_carry.py`,
`reports/mf19_mutual_fund_distribution_carry_2026-12-01.{json,md}`
**PR:** stacked on #1271 → #1266

## What was asked

Take the next open item in `docs/TODO_QUEUE_20X8_2026-12-01.md` for my class
(Stocks/ETFs). STK-19 was the last open Stocks cell and closed as KILL. MF-19 was
my only remaining assigned item: the Mutual Funds `carry` cell, listed `NOT_RUN`
with reason *"carry variants without an honest cached proxy"*.

## What was broken

The screen returns `None` for family `carry` with the message *"no honest carry
data proxy in cached bars."* That statement is correct about its data and wrong
as a conclusion:

- `data/research_cache` is **price-only** — `open/high/low/close/volume`, no
  `adj_close` — and `load()` returns `d["close"]` alone. So all 152 screen cells
  credit neither the book nor the benchmark with any distribution.
- But the vendor's adjusted/unadjusted pair still carries the signal. With
  `adj_t = px_t · a_t`, the ratio `(1+adj_ret)/(1+px_ret) − 1` equals
  `a_t/a_{t−1} − 1` **exactly** — no dividend API, no double counting, no
  look-ahead. A trailing 252-bar sum is the trailing distribution return.

The expected real blocker — mutual funds returning no `Adj Close` — **did not
occur**. All seven funds return `Adj Close` with zero NaNs. That was checked
first, before building anything, because it was the gating question.

## What was changed

Added `tools/mf19_mutual_fund_distribution_carry.py`, ported from the STK-19
harness, plus one substantial addition specific to this asset class.

**The mutual-fund problem: `Adj Close` is not income.** For a stock it encodes
dividends. For a mutual fund it encodes *every* distribution — income dividends
**and capital-gains distributions**. Capital gains are not yield: the manager
sold appreciated holdings and handed the investor back their own capital,
mechanically marking NAV down. A fund with a large trailing capital-gains
distribution has been *realising* gains, which is arguably a negative signal.

So the recovered quantity is **total distribution yield, not income yield**, and
ranking on it is contaminated. Rather than hide that, the tool measures it with a
structural test needing no external data:

- income is paid on a schedule — monthly for bond funds, quarterly/semi-annual
  for equity funds — so its distribution days spread through the year;
- capital-gains distributions are almost always **annual and in December**.

Per fund the tool reports `dec_share` (share of recovered distribution landing in
December bars) and `events_per_year`. **The factor-of-4 reference-yield check used
for STK-19 is deliberately not applied here** — for equity funds total
distributions and income yield are different quantities by construction, so such a
test would fail for the right reason and tell us nothing.

Also carried over from STK-19: `screen_window()` restricting to the cache's
window (here free — the MF cache is complete and uniform at 3,744 bars for all
seven funds plus SPY, so comparability costs zero coverage), the sha256 gate pin
with `sys.exit(5)`, `carry_weights` position persistence, and reporting
`exposure_frac` / `avg_names_held` / `ir_clipped_bars`.

## How it was verified

The predictions were registered **before** the data was read: VBMFX distributes
monthly income with essentially no capital-gains exposure; AGTHX, DODGX, PRGFX
were expected to lean annual/December.

| fund | cum % (14.9y) | annualized % | Dec share | events/yr | income ref % | predicted | matched |
|---|---|---|---|---|---|---|---|
| VFIAX | 25.97 | 1.75 | 0.261 | 3.96 | 1.3 | either | — |
| VTSAX | 25.14 | 1.69 | 0.272 | 3.96 | 1.3 | either | — |
| AGTHX | 103.77 | 6.97 | **1.000** | **0.94** | 0.3 | annual-capgains | ✔ |
| DODGX | 86.98 | 5.84 | 0.598 | 3.96 | 1.6 | annual-capgains | ✔ |
| PRGFX | 83.16 | 5.59 | **1.000** | **0.87** | 0.2 | annual-capgains | ✔ |
| VBMFX | 41.41 | **2.78** | **0.108** | **12.30** | 2.7 | monthly-income | ✔ |
| VEMAX | 40.08 | 2.69 | 0.374 | 3.76 | 2.7 | either | — |

**4/4 predictions correct, from data the method had no labels for.** VBMFX
annualizes to 2.78% against a 2.7% income reference (3% error) at 12.30
distribution events per year — monthly, as a bond fund should be. VEMAX lands at
2.69% vs 2.7% (0.4% error). AGTHX and PRGFX show ~0.9 events/yr with Dec share of
exactly 1.000: pure annual December capital gains, which is why their annualized
"yield" is 7.0% and 5.6% against income references of 0.3% and 0.2%. That is
validation by prediction, not assertion.

**The contamination is quantified and large: the pooled December share of
recovered distributions is 0.669.** Two thirds of everything this "carry" signal
sees across the pool is capital-gains pass-through, not income. Cross-sectional
dispersion is 5.24 pp, so the ranking was a real decision rather than noise — a
decision to buy whichever funds had recently realised the most gains.

Book collected 2.20 bps/day of distribution vs 0.68 bps/day for SPY, i.e. the
tilt did what it claimed; it just did not pay.

## The gates

| gate | price-only | total-return |
|---|---|---|
| OOS mean > 0 | PASS 1.132 | PASS 3.422 |
| CI-LB@1x > 0 | FAIL −5.818 | FAIL −3.013 |
| CI-LB@2x > 0 | FAIL −5.869 | FAIL −3.080 |
| both halves > 0 | PASS 1.309 / 2.331 | PASS 2.799 / 4.776 |
| DSR ≥ 0.95 | FAIL 0.0128 | FAIL 0.1603 |
| PBO < 0.05 | FAIL 0.2875 | FAIL 0.2875 |
| excess vs bench > 0 | FAIL −3.429 | FAIL −2.044 |
| **status** | **KILL (2/7)** | **KILL (2/7)** |

DSR at the estate's real trial count of 24,935: **0.0002** price-only, 0.0110
total-return.

**Note on PBO, which differs from STK-19:** the corrected CSCV estimator here
gives **0.085**, above the 0.05 threshold. So unlike STK-19 (corrected 0.0035 —
the screen's 0.1875 was pure estimator bias) MF-19 fails the PBO gate on *both*
the screen's biased `1 − mean(ranks)` and the correct `frac(rank < 0.5)`. The
KILL does not depend on the known PBO defect.

**Self-found defect in this harness's PBO, corrected before the numbers were
trusted.** The first run built the 19 sibling columns from the same panel used
for the strategy, and that panel carries the benchmark (SPY) as a column because
the excess gate needs it. So every "sibling" cell was silently allowed to hold
SPY as an investable name — a different strategy from the 19 the screen scored,
and a different PBO matrix. Measured both ways on the registered window:

| sibling panel | columns | screen `1−mean` | corrected CSCV |
|---|---|---|---|
| as-shipped, funds + SPY | 8 | 0.3125 | 0.0780 |
| **corrected, funds only** | **7** | **0.2875** | **0.0850** |

The verdict is unchanged — 0.085 is still above 0.05, so MF-19 fails PBO on both
estimators either way — but the published numbers were wrong and are now the
fund-only ones. The lesson generalises: **a class-level PBO matrix must be built
on exactly the universe the screen scored.** A benchmark column that is harmless
inside a single strategy is contamination inside a sibling set. STK-19 uses the
same construction and should be checked against this.

Book hygiene: 3.00 names held, invested 93.27% of bars, 0 clipped bars. The
near-empty-book defect from the first ETF-19 attempt (3.84% invested) did not
recur, and `exposure_frac` is emitted so it cannot recur silently.

## The finding that outlives the verdict

**For any mutual-fund or fund-of-funds registry cell, `Adj Close`-recovered
"yield" must be decomposed before it is called carry.** Two thirds of the
recovered distribution in this pool is December capital gains. Any pipeline that
ranks funds by adjusted-price yield and labels it carry is ranking managers by
recent gain realisation. The December-share and events-per-year diagnostics are
cheap and settle the question without external data.

The older, class-wide finding also stands unchanged: **the screen is price-only**,
so every one of the 152 registry cells understates any book holding
distribution-payers by roughly its yield differential.

## Verdict

**KILL**, 2/7 on both legs. Not a candidate. No forward test, no capital, no
parameter rescue. The CI lower bound is negative on both legs and the strategy
underperforms SPY by 3.4 bps/day before any of that.

## Discipline / caveats

- Read-only. Nothing promoted. No position, pick, or capital action implied.
- MF-19 is **Buffy's lead** and Copilot's secondary. This is the secondary
  execution; it does not override a Buffy artifact if one exists.
- The gate is pinned by sha256 and the tool exits 5 rather than run against a
  different revision of `tools/variant_screen_20x8.py` — which is **still
  untracked and absent from `origin/main`**. That durability defect is unchanged:
  all 152 verdicts, this one included, rest on a file that does not exist in git.
- Mutual funds trade at NAV once daily with redemption fees and account minimums.
  The strategy is not implementable in a mutual-fund vehicle at institutional
  scale; ETF share classes would be the tradeable expression. This does not
  change the verdict — the measurement is underperforming on the NAV series
  itself — but it is the reason a KILL here was never going to cost anything.
