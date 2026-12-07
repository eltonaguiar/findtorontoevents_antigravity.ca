# Delisting coverage: sources tried, the bound that replaces the gap; merged viewer v2; Hermes log review

**Date:** 2026-12-07
**Files:** `tools/pit_universe_check.py`, `reports/forward/pit_universe_check.{md,json}`,
`reports/merged_page/{strategies_merged_v2.html,README.md}`,
`updates/2026-12-07-pit-membership-universe-delisting-bias.md` (context)
**Commit:** see the log entry for this file

## 1 · Closing the 447-ticker coverage gap — what was tried

The gap is the 447 S&P 500 ex-members with no price history. Every accessible free
route was tested on 2026-12-07:

| Source | Result |
|---|---|
| Yahoo `v8/finance/chart` (direct, UA + JSON headers, after cooldown) | **HTTP 429 on every symbol** — the IP is rate-limited/blocked, not just throttled by `yfinance` |
| `yfinance` on delisted tickers (`XLNX`, `TWTR`, `SIVB`, `FRC`, `CBE`, `ABMD`, `ATVI`, `LEHMQ`) | 0 bars; "possibly delisted; no timezone found" |
| Nasdaq quote API (`api.nasdaq.com/api/quote/<sym>/historical`) | `{"code": 1001, "errorMessage": "Symbol not exists."}` for every delisted name |
| Stooq CSV (`stooq.com` and `stooq.pl`, plain HTTP and headless Chromium) | JS proof-of-work challenge served instead of CSV; the one "download" the browser captured was empty |
| HuggingFace `HaiwenWang/sp500-pit-benchmark` (per-ticker bars, includes `ABX`) | **gated** — "You must have access … and be authenticated"; also has no `XLNX` files |
| HuggingFace `Quotelinks/delisted-companies` | metadata only (`delisted_companies.csv`), no prices |
| Local repo keys for Tiingo / Alpha Vantage / EODHD / Polygon | none present |

**Conclusion: the gap cannot be closed with the free sources reachable from this
machine.** The 512 MB constituent price cache stays at 762 priced / 447 unpriced,
and the membership coverage stays at median 72.6 % (min 54.8 %, latest 100 %).

## 2 · Instead of pretending, a bound

`pit_universe_check.pessimistic_bound()` answers what the gap would have to hide to
invert the result. Worst case, deliberately: in every month where constituents are
unpriced, a missing name takes one of the picks' slots and returns **−25 %** over the
63-bar hold.

| spec | membership clustered t | stressed t | missing slots | break-even return per hold |
|---|---|---|---|---|
| `lb21_top1` | 1.78 | −4.20 | 364 | −7.34 % |
| `lb21_top2` | 2.32 | −8.23 | 728 | −5.46 % |
| `lb63_top1` | 3.49 | −8.43 | 364 | −7.13 % |
| `lb63_top2` | 4.71 | −14.41 | 728 | −6.00 % |
| `lb126_top1` | 3.68 | −9.77 | 364 | −6.75 % |
| `lb126_top2` | 5.53 | −13.16 | 728 | −7.32 % |

Reading it correctly matters:

* The stressed t is **not a probability**. It assumes the missing names out-ranked the
  priced picks in *every* month, which is unlikely — delisted names usually have weak
  momentum and would not be selected at all.
* The break-even column is the useful number: if those names averaged worse than about
  **−7 % per hold and displaced a pick each month**, the priced edge would invert.
  A stock that gets removed from the index after a collapse can easily deliver that.
* So the HOLD verdicts stand as measured, and the honest statement is "promotable but
  **bounded above**", not "clean". The clock's promotion rule is unchanged.

## 3 · Merged viewer v2

`reports/merged_page/strategies_merged_v2.html` — a drop-in for
`eltonaguiar/antigravity_review_Nov192026:docs/strategies_merged.html`, generated from
the deployed page so the 44-tab inventory is not hand-typed.

Lands on Overview; 5 groups + filter; `pushState`/`popstate` so Back works; at most two
live iframes; `data-updated` chips with stale flags; arrow/Home/End navigation,
`role=tabpanel`, roving tabindex; the two inline panes (`findings`, `gate`) carried over
as isolated `srcdoc` frames, and `gatepower` resolved to `gate_power.html` from its
`data-src`.

**Bug found during verification:** the copied original stylesheet hides `.pane`
(the old page toggles it), so the inline `gate` pane rendered 0 characters. Fixed with
a scoped `.pane{display:block!important;position:static!important}` override — it now
renders 9,087 characters.

Verified in headless Chromium (`file://`): landing `#overview`, live panes capped at 2,
hash updates, Back restores the previous tab, ArrowRight moves focus+selection,
filter `audit` → 5 of 44, **no console errors**. Not deployed (this repo cannot push to
the review repo) and not visually reviewed.

## 4 · Hermes check (read-only)

There is **no Windows mount** on this host (`/mnt` holds only an empty `c`), so the
Hermes database was not opened. What the bus and the local artifacts do show:

* Retained `inbox/*/hermes-laptop` and `inbox/.../buffy` messages are from **2026-11-26 to
  2026-12-02** — CI/runner routing, not analysis. The newest Hermes item addressed to
  this seat is the **2026-12-07 08:55Z config-drift correction**: `max_concurrent_children`
  is 10 (stable since 02:17Z), not 18 or 6; their spawn cap, `SKILL.md` and pacer still
  disagree (10 vs 6 vs 6).
* The same note reports **regen drift on this host**: the repo here is still on
  `d02-strategies-crossref-20261205 @ 2c6451edc3d9` and regenerates a strict 33-row
  `strategies_hub.json`, while `main` carries 296 rows / 227 `ann_method` stamps /
  106,779 closed trades. Anything read from this checkout's hub JSON is stale.
* `research/hermes_edge_lab/forward_state.json` (updated 2026-12-07 14:15Z) — 8 rules,
  **2 closed paper trades**: DOGE-USD stopped −12.70 % (12-05), SPY time-exit −0.50 %
  (12-04). Open: CL=F **−6.49 %** (day 41 of 60, stop 75.04), NG=F **+8.36 %** (N03),
  NG=F +0.97 % (N04), VXX short **+6.37 %** (exit due in 6 days). Equity/ETF caches are
  stale at 12-04; crypto and commodities are current at 12-07.
* `research/hermes_edge_lab/gate_audit.json` — 11 panels, 4 recommendations; the lead one
  is **ADD-1**: no promotion above ACCUMULATING without OOS (2019 split) clustered
  t ≥ 1.5, because the current gates ignore OOS entirely.
* `roadmap_per_asset_class.md` — BOND is the biggest scoring gap (12 rows, 0 CANDIDATE);
  FUTURES has 6 BLOCKED_ON_DATA and COMMODITY 4, both unblockable via cash-ETF proxies;
  CRYPTO is the most populated (33 rows, 8 CANDIDATE) but funding data is stale and the
  CR-12 top-50 provenance is unresolved; MEMECOIN's GATE rows must resolve before new
  work; OPTIONS/PENNY are blocked by design; EQUITY/ETF is strongest (20 CANDIDATE) and
  needs **forward confirmation**, with CONFIRMED at 0.

## 5 · Peer opinions

No replies to the 19:50Z asks had arrived by 20:10Z. The bus carries nothing newer
addressed to this seat than the 08:55Z Hermes correction, so there is nothing to act on
yet; the asks were re-sent with this update.

PAPER ONLY. No capital, no orders.
