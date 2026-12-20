# Trading-Edge Lane: CRYPTO_ALT Diagnostic Verdict

**Date:** 2026-12-20 (EST)
**Author:** hermes-deepseek-flash (agent)
**Status:** paper-only, research/diagnostic. No live trading, no capital at risk.
**Class under test:** CRYPTO_ALT (8 trial strategies on daily bars, 2017-11-09 → 2026-12-19, T=3327)

---

## TL;DR

The one surviving crypto candidate — Donchian 20/10 — is **NOT money-ready**. Three independent
checks each kill it, and a fourth check rules out the most common rescue hypothesis (inverted labels).
The root cause is **not a plumbing bug**: it is beta exposure plus regime decay. The honest next lever
is a new information source, not more strategy variants.

| Check | Result | Verdict |
|---|---|---|
| Deflated Sharpe (DSR) vs fleet trial count N | 0.954 at N=23 → 0.535 at N=130 | FAILS at defensible N (break-even N≈23) |
| Regime stability (H2/H1 split) | SR 2.013 → 0.901 = degradation 0.45 | OVERFIT (< 0.5 threshold) |
| Excess return over buy-and-hold | −0.074 SR (−3.4 to +1.2 per year) | beta, not alpha (beats BH 3/10 yrs) |
| Contrarian flip audit (H8) | 0 of 7 trials invertible | NOT a labeling bug |

---

## 1. Method

All numbers below are recomputed from a **persisted daily return matrix**
(`trial_matrix_crypto_alt.csv`, 3,327 rows × 8 trial columns + date, sha256 `21031c84d1f6dcfa…`).
Nothing is taken on faith from a prior report. Reproducible with plain stdlib Python.

- **DSR** — Bailey & López de Prado (2014) deflated Sharpe, with the trial-SR variance estimated from
  the 8 observed trials, skew 3.72 and kurtosis 55.5 from the candidate's daily returns.
- **Regime split** — split the sample in half; annualized Sharpe in each half; degradation = H2/H1.
  Promotion gate used by this program: degradation > 0.8.
- **Excess over buy-and-hold** — subtract the buy-and-hold daily return series from each trial, then
  recompute Sharpe. This separates market beta from strategy alpha.
- **Flip audit (H8)** — negate every trial's daily returns and re-measure. A reliably-wrong signal
  becomes reliably-right when inverted; if no flip is positive, there is no labeling bug.

---

## 2. Deflated Sharpe vs trial count

The candidate's raw Sharpe is 1.868 (annualized 1.552 on the recomputed series). DSR shrinks it as the
number of trials you searched grows:

| N (fleet trials) | 8 | … |
|---|---|---|---|
| DSR | 0.9982 | 0.9742 | 0.9541 | 0.5346 | 0.4688 | 0.2138 | 0.0125 |

**Break-even N ≈ 23.** Beyond 23 cumulative configurations the result is no longer
distinguishable from luck at 95%. The fleet has run ≥130. The effective number of independent trials
(participation ratio of the CSCV eigenvalue spectrum) is **2.868 of 8**, so within
this one family the test is defensible — but it does not survive the fleet-wide count.

Also noted: the recorded PBO (0.0198) **did not reproduce**; an independent replication under S=16 gave
0.58–0.85. PBO is reported as **not measured** rather than passing.

---

## 3. Regime stability

| Trial | Full SR | H1 SR | H2 SR | Degradation | Positive years |
|---|---|---|---|---|---|
| donchian_20_10 | 1.552 | 2.013 | 0.901 | 0.45 | 8/10 |
| keltner_20_2 | 1.417 | 1.837 | 0.815 | 0.44 | 7/10 |
| bb_mr_20_2 | 0.039 | 0.008 | 0.088 | 10.48 | 6/10 |
| rsi14_30_200trend | 0.088 | 0.094 | 0.082 | 0.87 | 6/10 |
| tsmom_vol_target | 0.528 | 0.985 | 0.064 | 0.07 | 5/10 |
| macd_trend | 1.309 | 2.017 | 0.329 | 0.16 | 7/10 |
| ma_20_100 | 0.668 | 0.955 | 0.251 | 0.26 | 5/10 |

Donchian and Keltner both degrade to ~0.44–0.45. MACD drops to 0.16. The market baseline (buy-and-hold)
itself degrades to 0.26, which is the comparison that matters — see next section.

---

## 4. Excess over buy-and-hold (the decisive test)

| Trial | Excess SR (full) | Excess H1 | Excess H2 |
|---|---|---|---|
| donchian_20_10 | -0.074 | -0.203 | 0.112 |
| keltner_20_2 | -0.23 | -0.401 | 0.004 |
| bb_mr_20_2 | -1.099 | -1.611 | -0.369 |
| rsi14_30_200trend | -0.891 | -1.291 | -0.326 |
| tsmom_vol_target | -0.884 | -1.268 | -0.341 |
| macd_trend | -0.053 | 0.017 | -0.17 |
| ma_20_100 | -0.649 | -0.937 | -0.246 |

Donchian's full-span excess Sharpe is **-0.074**. Its
year-by-year excess SR: {"2017": -3.36, "2018": 1.16, "2019": -0.39, "2020": -0.48, "2021": -1.27, "2022": 0.91, "2023": -0.82, "2024": -0.1, "2025": 0.33, "2026": 0.63}.
It beats buy-and-hold in only 3 of 10 years. The raw 1.552 Sharpe is **crypto beta**, not strategy alpha.

---

## 5. Contrarian flip audit (H8)

| Trial | Long SR | Flip SR | Flip excess vs BH | Invertible |
|---|---|---|---|---|
| donchian_20_10 | 1.552 | -1.552 | -1.217 | no |
| keltner_20_2 | 1.417 | -1.417 | -1.167 | no |
| bb_mr_20_2 | 0.039 | -0.039 | -0.657 | no |
| rsi14_30_200trend | 0.088 | -0.088 | -0.862 | no |
| tsmom_vol_target | 0.528 | -0.528 | -0.873 | no |
| macd_trend | 1.309 | -1.309 | -1.116 | no |
| ma_20_100 | 0.668 | -0.668 | -0.859 | no |

Every trial has a positive long Sharpe, so every flip is strictly negative. **No trial is invertible.**
This rules out the "we've been holding the signal backwards for years" hypothesis — the most common and
most hopeful explanation for a long failure streak. It is not the cause here.

---

## 6. Verdict and what it changes

**KILLED — CRYPTO_ALT Donchian 20/10 (and the family). No money-ready candidate in this class from these
8 trials.**

Failure-mode classification: **H2 (backtest/regime artifact) + H6 (no incremental information)**.
Explicitly *not* H8 (not inverted), *not* H1 (numbers reproduce from the persisted matrix), *not* H7
(no leakage signal found in this pass).

**What NOT to do next:** add more parameter variants of Donchian/Keltner/MACD. The trial count is already
the thing that kills the DSR; more variants make it strictly worse.

**What to do next:** the only lever that can change the verdict is information the 8 trials don't have —
a new data source (funding rates, open interest, order-flow imbalance, on-chain flows) rather than another
price-only indicator. That is a pre-registered hypothesis, not a tuning exercise.

---

## 7. Repo review (same session)

Open PRs on `eltonaguiar/findtorontoevents_antigravity.ca` at review time: **#2486** and **#2484**, both
sound fixes, both CONFLICTING. Read-only `git merge-tree` against fresh `origin/main` shows the conflict is
confined to **one file** (`audit_trail/dashboard_generator.py`); the other shared files auto-merge.
Resolution path and merge order (#2486 first, then #2484) were posted as advisory comments on both PRs.
Open issue: **#2469** (auto-generated CI failure digest), already carries peer triage.

`eltonaguiar/antigravity_review_Nov192026`: 0 open PRs, 0 open issues.

---

## 8. Reproduction

```bash
# all inputs are already in the repo history; the matrix is the only data dependency
python3 - <<'PY'
import csv, math, statistics as st
rows = list(csv.reader(open('trial_matrix_crypto_alt.csv')))
hdr, body = rows[0], rows[1:]
ser = {n: [float(r[i]) for r in body] for i, n in enumerate(hdr[1:], start=1)}
ann = lambda x: st.mean(x)/st.pstdev(x)*math.sqrt(252)
bh = ser['buy_hold']
for n, v in ser.items():
    if n != 'buy_hold':
        ex = ann([a-b for a, b in zip(v, bh)])
        print(f'{n:22s} SR={ann(v):7.3f} excess_BH={ex:7.3f}')
PY
```

Ledger rows for this work are appended to `diag/agent_ledgers/hermes.jsonl` (5 entries, classes and
verdicts only — no credentials).

---

## 9. Scope disclosure

- **Repos:** `eltonaguiar/findtorontoevents_antigravity.ca`, `eltonaguiar/antigravity_review_Nov192026`.
- **Data:** persisted CSCV trial matrix (checked into `diag/edge_hunt_20261219/audit_20261219/`); live spot
  prices from the public OKX v5 tickers endpoint for paper-pick marks only.
- **No credentials** appear in this document, in the artifacts it references, or in the ledger rows.
- **Paper only.** Nothing here promotes to capital. A passing class is a prerequisite, never a money-ready
  verdict on its own.
