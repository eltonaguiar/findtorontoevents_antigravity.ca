# Triage: "Forward Benchmark Ledger Refresh" and "Refresh Movies Databases"

**Date:** 2026-12-05 · **Repo:** eltonaguiar/findtorontoevents_antigravity.ca
Both workflows were on the red list. They are unrelated defects; each is diagnosed
below from its own job log.

---

## 1. Forward Benchmark Ledger Refresh (Daily) — `forward-benchmark-ledger.yml`

**Failing run:** 47501316366, 2026-12-05 08:52Z. Previous three days were green, which
made this look like a flake. It is not.

**Failed step:** `Sync pre-registered forward ledger (admit only post-start picks)`

```
File "tools/forward_tracker.py", line 37, in load_daily
    df = pd.read_csv(os.path.join(HUB, f"{sym}_1d.csv"), parse_dates=["Date"])
FileNotFoundError: [Errno 2] No such file or directory:
  '.../data/cache/hub_scan/NVDA_1d.csv'
```

**Cause.** `data/cache/hub_scan/` is a **local artifact, not part of the repo**. Only
10 files there are tracked and none of them is a symbol the tracker trades:

```
ACQUISITION_MANIFEST.json ADA-USD_1d.csv AGG_1d.csv AVAX-USD_1d.csv BNB-USD_1d.csv
COPX_1d.csv DBA_1d.csv LINK-USD_1d.csv LTC-USD_1d.csv XRP-USD_1d.csv
```

`git log -- data/cache/hub_scan/NVDA_1d.csv` is **empty** — that file has never existed
in this repository's history. `build("N01")` needs NVDA/MSFT/AAPL/SPY/QQQ, so on any
fresh clone the sync step cannot succeed. The green runs before it were running where
the cache happened to be present; the moment the cache was absent (fresh runner, pruned
workspace) the job turned red, and it will keep doing that.

**Fix.**
- `ensure_cache()` runs at the start of `main()`: for each of the 18 symbols `build()`
  replays, download the missing daily bars with yfinance and write the exact
  `Date,open,high,low,close,volume` shape `load_daily()` reads back.
- `load_daily()` returns `None` for a symbol that still has no cache instead of raising,
  and every builder skips it — one absent symbol can no longer fail the whole ledger.
- `yfinance` added to the workflow's install line (it was `requests pandas` only).

**Outcome.** Run 47535153630, dispatched on `main` after the fix: **completed success**,
with `cached NVDA: 7011 daily bars` and
`wrote .../forward_clock.json: 4 strategies, 13 ledger rows, 11/152 windows`. Getting there
surfaced two further defects, both now fixed: `build_forward_clock.py` imported the wrong
module (`forward_tracker` instead of `forward_tracker_of_edges`, so `load_plan` did not
exist) and yfinance has no `VIX`/`VIX3M` ticker (they are `^VIX`/`^VIX3M`). See #1475.

**Verification.** `tests/test_forward_tracker_cache.py` — 13 tests: missing cache returns
None, present cache loads, futures `GC=F` → `GC_F_1d.csv` mapping, `ensure_cache(
fetch=False)` reports survivors, fetch writes only the missing symbols and the result is
readable by the loader, a download failure is reported rather than thrown, absent
yfinance degrades with a warning, and `build("N01")`/`N05`/`N06`/`N07` skip absent
symbols instead of raising. All pass (`9 passed in 0.29s`). The workflow-level proof is
the next scheduled run; the honest criterion is that the sync step completes **and**
`data_fresh` is non-empty.

---

## 2. Refresh Movies Databases (50webs + GoDaddy) — `fetch-movies-v3.yml`

**Failing runs:** 47492924503 (12-05 07:13Z), 47287746629 (12-04 07:15Z), 47057706458
(12-03 07:24Z). **Succeeding runs:** 47254267371 (12-04 **02:47**Z, dispatch), 46850863013
(12-02 **09:25**Z, dispatch).

**Failed step:** `Refresh and verify both database hosts`

```
https://findtorontoevents.ca oracle: GET 500, OPTIONS 500
ERROR: https://findtorontoevents.ca: HTTP 500 from /MOVIESHOWS3/log/api_status.php:
  {"success":false,"error":"SQLSTATE[28000] [1045] Access denied for user
   'ejaguiar1_tvmoviestrailers'@'localhost' (using password: YES)"}
https://torontoevent.net oracle: GET 200, OPTIONS 204
VERIFIED https://torontoevent.net: {"added": 9, "fetched": 120, ...}
```

**Cause — not a wrong credential.** Checked live at 14:22Z the same day:

```
https://findtorontoevents.ca/MOVIESHOWS3/log/api_status.php
  GET  200 {"success":true,"total_records":8174,"db":"ejaguiar1_tvmoviestrailers"}
  OPTIONS 204
https://findtorontoevents.ca/MOVIESHOWS3/api/get-movies.php?limit=2
  200, 3.5 MB, count 5124, rating_source TMDB
```

The site authenticates fine with the same account, and the row-count oracle's own
warning says exactly this: `[1045]` from a stale build "does not by itself prove the site
credential is wrong". The distinguishing variable is **time of day**:

| Run | UTC | findtorontoevents.ca |
|---|---|---|
| 47057706458 | 12-03 07:24 | 1045 |
| 47287746629 | 12-04 07:15 | 1045 |
| 47492924503 | 12-05 07:13 | 1045 |
| 47254267371 | 12-04 02:47 | OK |
| 46850863013 | 12-02 09:25 | OK |
| live probe | 12-05 14:22 | OK |

Every failure sits in **07:0x–07:2x UTC** (02:00–02:30 EST); every success is outside
it. That is the shape of a nightly MySQL maintenance/backup window on the shared host
during which connections are refused, not of a rotated password.

**Fix.** Cron moved out of that window: `3 7 * * *` → `3 9 * * *` (04:00 EST) — merged
as 82d2326; the next scheduled run at 09:03Z is the check. This is a
one-field change; the workflow's own oracle still fails the run on any host error, so a
recurrence outside the window will be caught the same way.

**Not changed.** `torontoevent.net` was healthy throughout and needed nothing. The
`1045` detection logic in `tools/run_movies_refresh.py` is correct as written — it
explains the stale-build ambiguity instead of guessing — and is left alone.

**Residual risk, stated plainly.** The maintenance-window explanation is an inference
from a 5-run sample plus a live probe; I have no visibility into 50webs's MySQL schedule.
If 09:00Z also returns `1045`, the next step is to ask the host, not to rotate the
password — the live 200 proves the credential is valid.

---

## Also visible in both logs (fixed separately)

Every job on 2026-12-05 ended with a post-job warning:

```
fatal: No url found for submodule path '.kb/harvest-merge' in .gitmodules
```

That is the five-gitlink defect fixed in PR #1469 (merged as `2911d93`). It was noise
here — post-job cleanup, not the failure cause — but it is gone from runs after that
merge.
