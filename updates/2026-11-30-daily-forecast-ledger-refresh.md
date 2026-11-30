# Daily price-cache refresh so the forecast ledger resolves, and a published Brier (2026-11-30)

Closes IT-31. The ledger was not stuck because of a model problem — it was stuck because nobody
refreshed the price caches, so every forecast sat PENDING for want of a bar that did not exist yet.

## What was broken

`research/live_forecasts_2026-11-30.jsonl` holds 11 forecasts logged before their bar closed. The
scorer reads `data/cache/{stock_long,etf_long,intraday}` and `longpanel`, all of which stopped at
2026-11-27 (daily) and 2026-11-29 21:00 (hourly). Nothing refreshed them on a schedule, so 11/11
rows were PENDING and the programme had no forward number at all.

## What changed

**`tools/research/score_forecasts.py --publish`** — after scoring, writes
`research/FORECAST_SCOREBOARD.md` (Brier vs base rate, every resolved row with its realised move,
every pending row with its reason) and appends one line to
`research/forecast_scoreboard_history.jsonl` so the trend is tracked rather than overwritten.

**`tools/research/refresh_forecast_ledger.sh`** (new) — one locked pass: refresh every ledger
symbol's bars, then score, then publish. Idempotent; `--retries N --sleep S` for the settled-data
window.

**`tools/research/install_forecast_cron.sh`** (new) — idempotent crontab installer with a marker,
mirroring `tools/install_resolver_hygiene_cron.sh`. Two runs daily, both after the 21:00 UTC close:

| UTC | why |
|---|---|
| 22:10 (+2 retries at 22:20, 22:30) | same-evening resolution when Yahoo has settled |
| 08:35 | the window that empirically succeeds when 22:4x fetches do not (see `daily-prices-yf-refresh.yml`, 2026-11-16 evidence) |

Both wrap `flock -n /tmp/forecast_ledger.lock` and log to `logs/forecast_ledger/cron.log`.

Refresh rules the job inherits: Binance 1h for `*USDT` (Yahoo has no such ticker), Yahoo otherwise,
and **never the forming bar** — today's daily row is dropped until the session closes, the current
hour until the next boundary. A forecast cannot resolve on the bar it was made on.

## Published result (2026-11-30 18:33 UTC)

**4 of 11 resolved** (BTCUSDT 1h·1, ETHUSDT 1h·1, ETHUSDT 1h·4, SPY 1h·4):

| metric | value |
|---|---|
| hit rate | 0.750 |
| base rate (share of up-bars) | 0.250 |
| **Brier (model)** | **0.2424** |
| **Brier (base rate)** | **0.1875** |
| Δ Brier | **+0.0549** (model worse) |
| mean abs. confidence error | 0.491 |

| symbol | bar | h | p_up | realised | hit |
|---|---|---|---|---|---|
| SPY | 1h | 4 | 0.547 | +80.1 bp | ✓ |
| ETHUSDT | 1h | 4 | 0.540 | −21.0 bp | ✗ |
| ETHUSDT | 1h | 1 | 0.482 | −20.0 bp | ✓ |
| BTCUSDT | 1h | 1 | 0.491 | −17.8 bp | ✓ |

**Verdict: INSUFFICIENT (n=4).** Three of four calls were right, and the model still scores worse
than the base rate, because it was confident (0.49–0.55) on a set where only 25 % of bars went up.
That is miscalibration, not skill — the scoreboard says so rather than quoting the hit rate.

A verdict needs **30 resolved rows** (`MIN_FOR_VERDICT`), matching the rest of the programme. The
gate lives in `_verdict()` and is covered by `tests/test_forecast_scoreboard.py`: 4 rows can never
be published as a result, in either direction.

**Still pending (7):** five daily h1 rows (SPY, QQQ, AAPL, MSFT, NVDA) need the 2026-11-30 close —
they will resolve on the 22:10 UTC run; AVGO·h5 needs 2026-12-04, PYPL·h3 needs 2026-12-02.

## Verification

- `./tools/research/refresh_forecast_ledger.sh --retries 1` → exit 0, log shows per-symbol refresh
  results and `published research/FORECAST_SCOREBOARD.md`.
- Cron installed and checked: 2 lines, no duplicates, `diff` against the pre-install backup shows
  all 32 prior entries preserved (backup at `/tmp/crontab_backup_20261130T183343Z.txt`).
- `pytest tests/test_forecast_scoreboard.py` — gate, publish, and append-only history.

## Limits

- **The ledger is fixed at 11 rows.** This job makes those resolve; it cannot create new
  observations, so the scoreboard can never exceed n=11. New forecasts need a new ledger run
  (registered as IT-34) — until then, no Brier verdict is reachable at all.
- The cron runs **locally only**. Moving it to GitHub Actions needs a workflow file pushed, which
  is not authorised here; the workflow would also need `[skip ci]` on its commit to avoid loops.
- Nothing is pushed or published to a website: the scoreboard is a repo file.
- Same-evening resolution is not yet proven — the first 22:10 run has not happened. If Yahoo is
  unsettled at that hour, the 08:35 run is the fallback and the scoreboard simply stays at 4/11
  until then.
