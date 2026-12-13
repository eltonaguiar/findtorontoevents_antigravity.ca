# 2026-12-13 — Audit4: the challenger ledger

New page `audit_dashboard/audit4.html`, published to https://findtorontoevents.ca/audit4/ by a dedicated
workflow (`audit4-page.yml`).

## Why a new page rather than a panel on audit3

Audit3 answers "what do the strategies we run actually do". This answers a question nothing on the site could
answer: **what did we try in order to beat the incumbents, and what survived.** Those are different artifacts with
different lifetimes — audit3 refreshes hourly, this is a fixed record of two pre-registered backtest rounds — and
merging them would mean a page whose top half moves and whose bottom half must not.

## What it says

- Crypto round 2 (8 majors, 4h bars × 3y, 40 bps round trip, 56 pre-registered trials): `MA50200_LS` is the only
  challenger with no IS→OOS decay (pf 1.458 → 1.353, n=149 OOS), and its bootstrap 95% CI on the OOS mean is
  [-0.83%, +4.64%] — it crosses zero, so it is not proven.
- Multiclass round 2 (ETF/EQUITY/FOREX/COMMODITY/FUTURES, daily ~10y, 15 class·strategy cells): zero cells met all
  three admission tests. The binding constraint was sample size — the OOS window is ~5 months, so no class reached
  n=100 — which the page states as *underpowered*, not *disproven*.
- Three named causes: short OOS window, multiple testing (DSR 0.405 vs 0.95, PBO 0.20 on the 56-trial crypto
  family), and profit concentration (crypto winner's OOS P&L from BNB/ETH/LINK/SOL; BTC −11%, XRP −55%).

## Design

Deliberately unlike audit3's dark terminal: light paper, serif display type, one scrolling narrative instead of
tabs, per-class "report card" cards with verdict ribbons, and an IS-vs-OOS dumbbell per crypto strategy. The page is
**self-contained** — its data is embedded in a `<script type="application/json">` block, so there is no fetch path to
404 and no sidecar JSON to drift from the page.

## Guards

`audit4-page.yml` refuses to publish if the file is empty, if any of three content markers are missing, or if the
page renders a raw `inf`/`NaN` (which happened once during construction: a 2-trade 100%-win cell produced an infinite
profit factor, and it is now excluded from the comparison with a note rather than printed as a number).

## Verification

- Rendered in headless Chromium: 6 report cards, 7 dumbbell rows, no horizontal overflow, title present.
- Workflow's own post-deploy step curls https://findtorontoevents.ca/audit4/ until 200 and greps the title marker.
