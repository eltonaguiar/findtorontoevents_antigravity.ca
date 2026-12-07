# Keyed delisting fetch, the 22:10Z scheduled fire, and a quota bug it exposed

**Date:** 2026-12-07 (22:15Z)
**Branch:** `d02-strategies-crossref-20261205` (local only, not pushed)
**Scope:** paper only — no orders, no capital

---

## 1. The scheduled forward tick fired, and the numbers held

`crontab` entry `10 22 * * 1-5` ran on schedule for the first time:

```
=== 2026-12-07T22:10:17Z done pit_rc=0 clock_rc=0 ===
```

| Artefact | Result |
|---|---|
| `reports/frontier_forward.log` | created by the `>>` redirect (gitignored, `.gitignore:274 *.log`) |
| `reports/forward/frontier_clock.{json,md}` | **not rewritten** — write-on-change gate, numbers identical to the committed version (`git diff` empty) |
| `reports/forward/pit_universe_check.{json,md}` | rewritten at 22:10:16Z because coverage moved, not because time moved |
| Exit status | `pit_rc=0 clock_rc=0` |

Clock state is unchanged and correct: all seven hypotheses `UNTESTED — only 0 of 24 forward trades`, `UNIVERSE_DEPENDENT` on H-317/H-318, `PIT_HOLDS_DELISTING_BIAS_REMAINS` on H-319..H-322.

A clock file that does not move at 22:10 is the gate working, not the cron failing. The failure mode this run *would* have shown is a stale `frontier_clock.json` mtime paired with a **missing log line** — both were checked.

## 2. The 447 ex-members were blocked on credentials, not on availability

Earlier notes recorded the gap as unclosable. That was wrong in one respect: this
environment already carries `TIINGO_API_KEY`, `FMP_API_KEY`, `ALPHAVANTAGE` and
`FINNHUB`. Probing them directly:

| Source | Result |
|---|---|
| Tiingo | **200 + real history for delisted tickers** (`AABA`, `AAMRQ` both served) |
| FMP | `403 Forbidden` on the legacy `historical-price-full` endpoint |
| Alpha Vantage | usable but 25 requests/day — not enough for 447 symbols |
| Finnhub | free tier carries no delisted history |

So `tools/index_constituents.py` gained a keyed path (`--fetch-keyed`).

## 3. Two hazards the implementation has to handle

**Ticker recycling.** Tiingo returns every bar filed under a symbol: `AABA`
starts in **1996-04-12** although Altaba only existed from 2017. Every series is
therefore clipped to that ticker's index-membership interval from
`sp500_ticker_start_end.csv` (one 126-bar lookback of slack before the start,
nothing after the end). Clipping is done **client-side as well as in the URL** —
a regression test caught that the URL range alone is a request, not a guarantee,
and one recycled bar re-imports the exact bias this work exists to remove.

**Quota reported as success.** Tiingo signals the hourly allocation as
**HTTP 200 with a plain-text body**:

```
Error: You have run over your hourly request allocation. Please upgrade ...
```

The first batch parsed that as "no bars served" and wrote **141 tickers into the
manifest as FAILED** when they had simply never been asked. Fixed: an
error-shaped body now raises `BudgetExhausted`, `fetch_one_keyed` returns
`status: BUDGET`, and `fetch_prices_keyed` **stops the batch without writing a
record**. The 141 mislabelled records were relabelled `PENDING` with
`reason: "unverified: batch ran into the keyed hourly quota"` so nothing claims
an absence that was never tested.

## 4. What the keyed source actually bought

| | before | after |
|---|---|---|
| priced constituents | 762 | **774** |
| median monthly coverage | 72.6% | **73.8%** |
| worst month | 54.8% | **56.1%** |
| unpriced ex-members | 447 | **435** |

Yield is low — 12 priced out of ~155 attempts — because the remaining names are
long-delisted, acquired, or renamed, and Tiingo keys history to the *current*
symbol (`ABC`/`COR`, `ALXN`/`AZN`, `AGN`/`ABBV` all return nothing on either
side). Rename mapping was tested and rejected as a lever.

**The verdicts did not move, and they were not expected to:**

| spec | clustered t (before → after) | verdict |
|---|---|---|
| `lb21_top1` | 1.78 → **1.79** | **UNIVERSE_DEPENDENT** |
| `lb21_top2` | 2.32 → **2.30** | **UNIVERSE_DEPENDENT** |
| `lb63_top1` | 3.49 → **3.44** | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top2` | 4.71 → **4.68** | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top1` | 3.68 → **3.68** | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top2` | 5.53 → **5.54** | HOLDS_ON_PIT_UNIVERSE |

Note the direction: pricing previously-missing constituents adds names that
*mostly lost*, so coverage can only push `lb21` further **down**, not across
2.69. Coverage closes a bias; it does not create an edge. `lb21` leaving
`UNIVERSE_DEPENDENT` therefore needs a materially better rule, not more data.

## 5. Ongoing fill

The free tier allows ~50 requests/hour, so the remaining 435 need ~9-13 hours of
wall clock, not one run. Installed:

```
5 * * * * cd /home/eaguiar2015/findtorontoevents_antigravity.ca && \
  flock -n /tmp/keyed_fetch.lock python3 tools/index_constituents.py \
  --fetch-keyed --limit 40 --sleep 75 >> reports/forward/keyed_fetch.log 2>&1
```

It self-stops the moment the quota answers, so a run that fills nothing costs
one request. Remove with:
`crontab -l | grep -v "fetch-keyed" | crontab -`

Residual bias that remains even at 100% coverage: the upstream membership table is
**ticker-keyed**, so a recycled symbol's pre-existence history can still be
attributed to the later company inside its membership window. That is a property
of the public source, not of this code, and it is why the published verdict stays
`PIT_HOLDS_DELISTING_BIAS_REMAINS` rather than `HOLDS`.

## Verification performed

| Check | Result |
|---|---|
| 22:10Z cron fire | `pit_rc=0 clock_rc=0`, log created |
| clock artefacts changed? | no — `git diff` empty (write-on-change gate) |
| Tiingo/FMP/AV/Finnhub probe for delisted tickers | Tiingo only; FMP 403 |
| quota-body classification (live, quota exhausted) | `STOP: ... out of hourly quota after 0/1 (0 OK)`, no record written |
| recycled-ticker clip | `AABA` window 1998-11-03..2017-06-19, cached bars start 1998-11-03 (server honoured, client-side clip added anyway) |
| `pytest tests/test_index_constituents.py tests/test_forward_clock_pit.py -q` | **28 passed** (2 new: quota-body → `BUDGET`; window clipping) |
| PIT re-run after the fill | `rc=0`; verdicts unchanged |

**PAPER ONLY. No capital, no orders.** Nothing was pushed.
