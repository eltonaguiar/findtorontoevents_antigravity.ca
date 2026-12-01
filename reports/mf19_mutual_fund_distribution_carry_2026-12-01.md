# MF-19 — Mutual-fund distribution-yield carry (point-in-time)

Generated 2026-12-01T12:14:20.454432+00:00Z · window **registered window 2012-01-03..2026-11-20** · 3744 bars · bench `SPY` · cost 20 bps

## Verdict

**KILL (2/7 price-only; 2/7 total-return)**

| gate | threshold | measured | result |
|---|---|---|---|
| OOS mean > 0 | — | 1.132 | PASS |
| CI-LB@1x > 0 | — | -5.818 | FAIL |
| CI-LB@2x > 0 | — | -5.869 | FAIL |
| both halves > 0 | — | 1.309 / 2.331 | PASS |
| DSR >= 0.95 | — | 0.0128 | FAIL |
| PBO < 0.05 | — | 0.3125 | FAIL |
| excess vs bench > 0 | — | -3.429 | FAIL |

## What was NOT_RUN, and why that was incomplete

`tools/variant_screen_20x8.py` returns `None` for family `carry` with the reason *"no honest carry data proxy in cached bars"*. That is correct for its data: `data/research_cache` holds only `open/high/low/close/volume` and `load()` returns `d["close"]`, so neither the book nor the benchmark is credited with any distribution. It is not evidence that no proxy exists.

Since `adj_t = px_t · a_t`, the ratio `(1+adj_ret)/(1+px_ret) − 1` recovers `a_t/a_{t−1} − 1` exactly — no dividend API, no double counting, no look-ahead. A trailing 252-bar sum is the trailing distribution return.

## What makes mutual funds different from STK-19

For a stock `Adj Close` encodes *dividends*. For a mutual fund it encodes **every** distribution: income dividends **and capital-gains distributions**. Capital gains are not yield — the manager sold appreciated holdings and handed the investor back their own capital, mechanically marking NAV down. A fund with a large trailing capital-gains distribution is one that has been *realising* gains, which is arguably a negative forward signal.

So the recovered quantity is **total distribution yield, not income yield**, and ranking on it is contaminated. This cell measures the contamination instead of hiding it, using a structural test that needs no external data: income is paid on a schedule (monthly for bond funds, quarterly or semi-annual for equity funds), while capital-gains distributions are almost always **annual and in December**.

The factor-of-4 reference-yield check used for STK-19 is deliberately **not** applied: for equity funds total distributions and income yield are different quantities by construction, so the test would fail for the right reason and tell us nothing.

## Structural fingerprint (the real validation)

`cum %` is **cumulative over the 14.9-year window**, not annual. A cumulative 100% is a ~6.7%/yr fund, not a 100% yield — the annualized column is there so the cumulative cannot be misread.

| fund | cum dist % | annualized % | Dec share | events/yr | income ref % | predicted |
|---|---|---|---|---|---|---|
| VFIAX | 25.97 | 1.75 | 0.261 | 3.96 | 1.3 | either |
| VTSAX | 25.14 | 1.69 | 0.272 | 3.96 | 1.3 | either |
| AGTHX | 103.77 | 6.97 | 1.000 | 0.94 | 0.3 | annual-capgains |
| DODGX | 86.98 | 5.84 | 0.598 | 3.96 | 1.6 | annual-capgains |
| PRGFX | 83.16 | 5.59 | 1.000 | 0.87 | 0.2 | annual-capgains |
| VBMFX | 41.41 | 2.78 | 0.108 | 12.30 | 2.7 | monthly-income |
| VEMAX | 40.08 | 2.69 | 0.374 | 3.76 | 2.7 | either |

- Pooled December share of recovered distributions: **0.669** (an income-funded pool should be well under 0.5).
- Control — monthly-income fund classified correctly: **1/1** ['VBMFX']
- Control — growth funds showing annual/Dec-concentrated pattern: **3/3** ['AGTHX', 'DODGX', 'PRGFX']
- Cross-sectional dispersion of mean trailing distribution yield: **5.24 pp** (needs > 2 pp to be a real test).

The prediction was made before the data was read: VBMFX distributes monthly income and holds essentially no capital-gains exposure. A method genuinely reading distributions must classify it as monthly/low-December without being told what it is. The growth funds were predicted to lean annual/December. This is validation by prediction, not by assertion.

## Gates

- Book collected **2.20 bps/day** of distribution vs benchmark **0.68 bps/day** on the same window.
- DSR 0.0128 at the screen's 160 trials; **0.0002** at the estate's real 24935 trials.
- PBO: screen scheme `1 − mean(ranks)` = 0.3125; corrected CSCV `frac(rank < 0.5)` = 0.078. The gate needs < 0.05 and the screen's estimator is biased upward — see `reports/REVIEW_ROUND_20261201_COPILOT.md`.
- Book hygiene: 3.0 names held, invested 93.27% of bars — a near-empty book (the ETF-19 first-attempt defect) did not recur.
- 0 daily distribution returns ≥ 25% clipped by the guard (same guard as STK-19, count reported rather than silent).

## Discipline

Read-only. No pick promotion, no capital, no forward test, no parameter rescue. Gate pinned by sha256; the tool exits 5 rather than run against a different revision of `tools/variant_screen_20x8.py`, which is **still untracked and absent from `origin/main`** — all 152 registry verdicts, this one included, rest on a file that does not exist in git.

MF-19 is Buffy's lead and Copilot's secondary; this is the secondary execution and does not override a Buffy artifact.
