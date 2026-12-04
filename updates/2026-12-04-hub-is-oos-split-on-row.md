# Strategy hub: every row now shows its IS/OOS split

Date: 2026-12-04
File: `tools/strategy_hub.py` (`render()` → `row_split()`)

## Problem

The variation lab established that **ET-02 passes both halves** — IS 0.614%/trade at t=2.64,
OOS 1.031% at t=3.33 — but that lived only in `reports/h284_h286_variation_lab_2026-12-04.md`.
Anyone reading the hub saw a single blended figure (n=753, +0.77%) and could not tell whether
the rule held up after 2018. The strongest rule on the roster was, on the page, indistinguishable
from a rule that only worked in the 2000s.

## Change

`row_split(trades)` computes both halves from the row's **own** trades — the ledger the hub
already holds — and renders them under the status chip:

```
CANDIDATE  beats buy-and-hold SPY +11.5%/yr
           IS +0.61 (t2.64, n471) · OOS +1.03 (t3.33, n282)
```

Same fixed boundary the research uses, as module constants rather than a per-row claim:
IS ≤ 2018-12-31, OOS ≥ 2019-01-01. The numbers also go into the row drilldown (`detail.split`).

It is computed, not pasted. That matters twice over: it reproduces the lab's ET-02 figures
exactly (0.61/2.64/471 and 1.03/3.33/282), and every one of the 156 rows gets the same
treatment, so nobody can quote a hand-written "OOS pass" for one rule and leave the others
without one.

## What it exposes

- Rows with no pre-2019 history now read `IS n=0 · OOS ...` instead of hiding a
  post-2019-only measurement behind a blended mean — which is the honest description for
  several crypto rows.
- Rules that only worked late, or only worked early, are now visible at a glance rather than
  after reading a markdown report.

## Verification

- `python3 -m py_compile tools/strategy_hub.py` passes; the hub regenerates (156 strategies,
  status counts unchanged).
- ET-02's row on the live server: `IS +0.61 (t2.64, n471) · OOS +1.03 (t3.33, n282)` —
  identical to the variation lab's independently computed figures.
- Note: the published `strategies_hub.json` is assembled from a copy taken before the row
  loop, so the split appears on the page and in the drilldown, **not** in the JSON payload.
  Attempting `s["split"] = ...` there is silently dropped; the code says so.

## Found while verifying: 17 rows were counting placeholder fixtures as evidence

Regenerating the page to check the split showed **BLOCKED_ON_DATA had dropped from 15 to 0**
and ACCUMULATING had risen 39 → 54. The cause was not the split change:

- 17 rows — **all ten OP-\* and the seven blocked FU-\*** — carried 3 (options) or 5
  (futures) trades with `entry_ts 2024-01-01T00:00:00Z`, `entry_px 400 → 405` on SPY, and
  `data_source` still reading `option-chain/intraday (missing)`;
- 2024-01-01 is a market holiday, and those prices are not SPY's. They are placeholder
  fixtures, not measurements, and the ladder was promoting rows on them.

Two changes:

1. The fixture trades are removed from `docs/strategy_hub/submissions/buffy.json`; the rows
   now record `rejected_stub_trades` and the reason instead of a fake `n`.
2. `strategy_hub.py` refuses the whole class: **a row whose own `data_source` says the feed
   is missing cannot hold evidence**, its trades are discarded, and its status is
   `BLOCKED_ON_DATA` with `no feed in this repo`. The ladder only knew `n=0 → OBSERVE`, which
   hid *why* a row had no evidence. The guard clears itself the moment a row's data_source
   stops saying "missing".

After the fix the counts are back to their pre-contamination values (BLOCKED_ON_DATA 15,
ACCUMULATING 39) and the page contains **zero** stub timestamps.

PAPER ONLY. No orders, no capital.
