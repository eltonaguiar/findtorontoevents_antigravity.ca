# Net liquidity: keyless sources that Actions can actually reach

**Date:** 2026-12-09
**Card:** t_d9293373 — `net liquidity has no reachable keyless source from Actions egress`

## What was broken

`hayes_liquidity_index` needs three macro inputs — WALCL (Fed balance sheet),
RRPONTSYD (overnight reverse repo) and WTREGEN (Treasury General Account).
`fred_liquidity.get_net_liquidity()` reported `available=False` on every
scheduled scan because both FRED routes were dead from GitHub Actions egress:

* the keyed API answers **HTTP 400** (the `FRED_API_KEY` repo secret is stale),
* the keyless `fred.stlouisfed.org` CSV/text endpoints are **blocked**: HTTP/2
  is reset in <1s (`curl rc=92`), HTTP/1.1 receives zero bytes at 60s
  (`curl rc=28`).

So no `FRED_CSV_*` budget could recover it, and the scan logged

```
[fred_liquidity] FRED unavailable — net liquidity (WALCL/RRPONTSYD/WTREGEN) ... (available=False)
```

every hour.

## What changed

`alpha_engine/bond_data_fred.py` gained a **keyless public-mirror rung** inside
the existing backend chain (no second fetch path in `fred_liquidity`):

| series | source | units |
|---|---|---|
| WALCL | Fed H.4.1, "Total assets" (federalreserve.gov) | millions, weekly Wed |
| WTREGEN | Fed H.4.1, "U.S. Treasury, General Account" (same page) | millions, weekly Wed |
| RRPONTSYD | NY Fed reverse-repo operations (markets.newyorkfed.org) | dollars → billions |
| WTREGEN fallback | Treasury Daily Treasury Statement (api.fiscaldata.treasury.gov) | millions, Wednesdays only |

Details:

* The H.4.1 page is fetched **once per run** and shared by WALCL and WTREGEN;
  the prior-week point comes from the release's own "Change since <date>"
  column, so no second page and no date guessing.
* The mirror rung runs **before** `fredgraph.csv`, so a covered series never
  pays the doomed 8s + 30s CSV probe.
* Per-run, **per-host** circuit state (`_RUN_STATE["mirror_dead"]`): an
  unreachable mirror host costs one probe per run, not one per series.
* `fred_liquidity` now warns once about exactly the outputs that degraded
  (net liquidity vs. the 10Y-2Y yield curve) instead of always naming both,
  and logs one greppable line when the input is real:
  `[fred_liquidity] net liquidity available: Fed BS $... - RRP $... - TGA $... = $...`.
* The probe input in `.github/workflows/fred-macro-refresh.yml`
  (`probe_fred_csv=true`) now measures the candidate hosts too.

## Reachability, measured from Actions egress

Probe dispatch **48238701414** on branch `fix/netliquidity-keyless`
(2026-12-09 05:48Z):

```
PROBE fredgraph:T10Y2Y mode=default  rc=92 :: curl: (92) HTTP/2 stream 1 was not closed cleanly
PROBE fredgraph:T10Y2Y mode=--http1.1 rc=28 :: curl: (28) Operation timed out after 45002 ms

PROBE h41_current   rc=0 :: http=200 ttfb=0.055 total=0.067 bytes=681346
PROBE h41_ddp       rc=0 :: http=200 ttfb=0.082 total=0.083 bytes=44433
PROBE nyfed_rrp     rc=0 :: http=200 ttfb=0.219 total=0.219 bytes=3581
PROBE treasury_tga  rc=0 :: http=200 ttfb=0.460 total=0.460 bytes=4261
PROBE stlouis_api   rc=0 :: http=400 (keyless request without api_key)
```

## Accuracy check against FRED

Values were compared with the real FRED series from a host where FRED is not
blocked (2026-12-09):

| series | FRED | mirror |
|---|---|---|
| WALCL 2026-12-02 | 6,737,773 | 6,737,773 |
| WALCL 2026-11-25 | 6,732,044 | 6,732,044 |
| WTREGEN 2026-12-02 | 962,700 | 962,700 |
| WTREGEN 2026-11-25 | 902,038 | 902,038 |
| RRPONTSYD 2026-11-01..12-09 | 25/25 dates | all 25 identical |

Live end-to-end run of `get_net_liquidity()` with no API key:

```
fed_bs_b=6737.8  rrp_b=0.5  tga_b=962.7  net_liquidity_b=5774.6
liquidity_trend=CONTRACTING  change_pct=-0.94  available=True
```

## Tests

`tests/test_fred_keyless_mirrors.py` (new, network-free) pins: H.4.1 parsing and
week-over-week derivation, one H.4.1 fetch for both series, NY Fed
sum-per-date + dollars→billions, Treasury Wednesday-only fallback, the mirror
rung restoring `available=True` when the key is rejected and fredgraph is
blocked, one probe per dead host per run, and that a mirror outage falls
through to `fredgraph.csv` rather than killing it.

`tests/test_bond_data_fred_circuit.py` and
`tests/test_fred_consumers_degrade_once.py` keep their contracts; both now
disable the mirror rung so the suite stays offline.

Result: **25 passed**.

## Not addressed here

The 10Y-2Y yield curve (`T10Y2Y`) and `macro_data_pipeline`'s inputs have no
mirror yet, so they still degrade to the Yahoo fallback with one warning per
module. Treasury's daily yield-curve CSV would be the natural keyless source.
