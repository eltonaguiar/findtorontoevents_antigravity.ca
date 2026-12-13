# Sports CLV: a writer, a closing-line capture, and a gate that can go red

2026-12-13 · `ejaguiar1_sportsbet` @ `mysql.50webs.com`

## 1. What was broken

`lm_sports_clv` has had readers and no writer since 2026-02-12. Three separate
things were true at once, and each one alone was enough to keep the table dead:

1. **No writer.** `live-monitor/oddsharvester_clv_backfill.py` was the intended
   producer, but its only persist path POSTs to
   `live-monitor/api/sports_clv.php?action=inject`. That file has never existed
   in this repo (`git log --all -- live-monitor/api/sports_clv.php` is empty;
   `live-monitor/api/` contains 21 `sports_*.php` files and not that one).
   `--save-json` writes to the Actions ephemeral runner and is deleted with it.
2. **No close to capture from.** `lm_sports_clv` is fed per-book line movement.
   `lm_sports_odds` is an upsert table — `INSERT IGNORE` plus
   `DELETE … WHERE sport = ? AND commence_time >= NOW()` on every refresh
   (`live-monitor/api/sports_odds.php`, action `fetch`). Nothing keeps a
   timestamped series, so a "closing price" can only ever be reconstructed at
   *close time*, never afterwards. The `lm_sports_odds_history` table that
   several docs and PHP files reference **does not exist** on this database:

   ```
   SELECT COUNT(*) FROM lm_sports_odds_history;
   -- ERROR 1146 (42S02): Table 'ejaguiar1_sportsbet.lm_sports_odds_history' doesn't exist
   ```

3. **Nothing could fail.** `sports-betting-refresh.yml` stayed green because
   the scraper exits 0 when `oddsharvester` is missing, and on 2026-11-28 every
   sports workflow had its `schedule:` removed when the product was scrapped
   (`updates/2026-11-28-empty-category-cleared-and-sports-db-scrapped.md`). A
   disabled cron is not a red build.

### The measured state of the ledger (2026-12-13, read-only)

| quantity | value |
|---|---|
| rows in `lm_sports_clv` | 10,101 |
| distinct events | 176 |
| rows where `bookmaker_key = 'pinnacle'` | **0** |
| rows observed inside [kickoff−15min, kickoff] | 8 (0.08%) |
| rows where `closing_price = opening_price` | 5,515 (54.6%) |
| worst `clv_pct` | −2852.387 (`fanduel`, opening 31.00 → closing 1.05) |
| last `last_updated` | 2026-05-13 21:54:42 |
| Pinnacle rows in `lm_sports_odds` (the feed) | 1,084 over 177 events, last written 2026-05-14 21:22:46 |

Two conclusions that change the shape of the fix:

* **The zero is a V5 (venue-guard) failure, not a data-thinning artefact.** The
  pre-registration accepts only a Pinnacle no-vig close. Pinnacle *is* offered
  by the odds feed (1,084 rows) — it has simply never been copied into the CLV
  ledger, because the legacy backfill collapsed to `PREFERRED_BOOKS` and the
  scraper never ran.
* **A `closing_price` that equals `opening_price` on 54.6% of rows is not a
  close, it is a copy.** Combined with `clv_pct` reaching −2852%, the legacy
  column is worse than empty: it looks populated. `clv_pct` was also hitting
  rows whose `outcome_point` differed from the open's, because the table's
  unique key is `(event_id, bookmaker_key, market, outcome_name)` — it omits
  `outcome_point`, so a spread at −3.5 and the same spread at −4.5 overwrite
  each other. That is why the closing capture writes `h2h` only, with
  `outcome_point = NULL`.

## 2. What was added

| file | role |
|---|---|
| `live-monitor/sports_clv_writer.py` | The writer. Upserts `lm_sports_clv` (open is write-once, close updates, `clv_pct` computed by SQL from the preserved open) and injects the frozen §8 bet row. Direct MySQL, no PHP deploy, no hardcoded credential. |
| `live-monitor/pinnacle_closing_capture.py` | The closing-snapshot job. Both legs of Pinnacle's two-way main line, for events inside [kickoff−15min, kickoff]. |
| `live-monitor/sports_clv_freshness.py` | The assertion that can go red: rows in the last 25 h, per the 2026-05-09 report's SQL. |
| `live-monitor/sql/sports_clv_v3_2026_12_13.sql` | `lm_sports_clv_bets` — the §8 bet ledger. Additive; `lm_sports_clv` is untouched. |
| `.github/workflows/sports-clv-closing-capture.yml` | 10-minute cron, kill-switched, with the freshness gate as a second job. |
| `tests/test_sports_clv_{writer,freshness}.py`, `tests/test_pinnacle_closing_capture.py` | 41 offline tests. |

### Why direct MySQL and not `sports_clv.php?action=inject`

The card allowed either. The DB is reachable from Actions and from this box, so
a direct writer is verifiable end to end without shipping PHP to a shared host
whose `.env` holds the only API key. It also keeps the credential explicit:
`connect()` refuses to run without `SPORTS_DB_PASS` rather than falling back to
a hardcoded value the way `sports_odds_key_ok()` does.

The read path is untouched: `sports_ml.php`, `sports_bets.php`,
`sports_picks.php` and `sports_forensics.php` still read the same table.

### Why Pinnacle absence is reported, never substituted

`pinnacle_h2h()` returns `None` (book absent) versus `{}` (book present, market
absent), and `analyse_event()` maps those to `pinnacle_missing` and
`pinnacle_no_h2h`. A soft book is never written. That is deliberate: soft-book
CLV is the metric the pre-registration forbids, and the legacy ledger's
15 bookmakers were all soft books, which is exactly how a 0-Pinnacle ledger
still looked "full".

### Credit budget

The Odds API free tier is 500 credits/month. `/v4/sports/<key>/events` costs 0
credits, so the event universe is polled free on every tick; `/odds` is called
only for a sport that actually has an event inside the window (1 credit). An
idle tick spends nothing.

Measured: 7 credits for a 11-sport 24-hour probe, 4 credits for a 15-minute tick
that caught 4 events. A normal slate at a 10-minute cadence is roughly 20–40
credits/day — over the free tier if left on 24/7. `capture()` therefore takes a
`budget` of `{used, limit}` (default limit 450) and refuses to make the paid
call once the month is spent, and every charge is metered into
`lm_sports_credit_usage`, the same table `sports_odds.php` charges to.


## 3. Verification

| check | result | how |
|---|---|---|
| offline tests | **46 passed** | `python -m pytest -q tests/test_sports_clv_writer.py tests/test_pinnacle_closing_capture.py tests/test_sports_clv_freshness.py` |
| migration applied | `lm_sports_clv_bets` exists, 39 columns | `information_schema.columns` on the live DB |
| writer round-trip on the real schema | open preserved (2.0000), close updated (1.8500), `clv_pct` = −7.5000, `first_seen` unchanged | two `write_clv_rows` snapshots against a `SELFTEST_…` event id, then deleted |
| freshness gate on live data, before | exit **1**, `0 row(s) in the last 25h` | `python live-monitor/sports_clv_freshness.py --hours 25` |
| live 24h probe | 18 events in window, **10 with Pinnacle**, 20 legs, 6 `pinnacle_missing`, 2 not-two-way, **7 credits** | `workflow_dispatch`, run 49175098554 |
| live in-window write | **4 rows**, 2 events, both legs, 14 min before kickoff | `workflow_dispatch`, run 49175343592 |
| freshness gate on live data, after | exit **0**, `4 row(s) in the last 25h` | same command |

The writer round-trip is the important one: it proves the `ON DUPLICATE KEY`
statement behaves on the real MyISAM table, not just in a fake cursor. The
self-test rows were removed afterwards (`SELECT COUNT(*) … WHERE event_id =
'SELFTEST_clv_writer_20261213'` → 0).

The gate flipping from 1 to 0 across the write is the second important one: a
check that is always red is as useless as one that can never be red.

Full numbers: `reports/sports_clv_capture_feasibility_2026-12-13.md`.

### A live failure worth keeping

The first dispatch failed on `No module named pytest` — the deps step installed
only `pymysql`. Fixed in #2241. The second dispatch was cancelled by its own
`concurrency: cancel-in-progress: true` when a back-to-back dispatch arrived:
correct behaviour for a time-boxed snapshot, but it means probe dispatches must
be spaced out.


## 4. Posture

The capture is **armed but not fired**. Both jobs are gated on the repository
variable `SPORTS_CLV_CAPTURE_ENABLED`; while it is unset, the 10-minute cron
skips both, so the scrapped product is not quietly resurrected and the schedule
costs no runner minutes. Turning it on is one command:

```
gh variable set SPORTS_CLV_CAPTURE_ENABLED --body true -R eltonaguiar/findtorontoevents_antigravity.ca
```

`SPORTS_DB_PASS` was added as a repo secret so the write path works when armed.

## 5. Limitations

* The odds feed itself is dead: `lm_sports_odds.last_updated` max is
  2026-05-24, and the five sports workflows lost their `schedule:` on
  2026-11-28. Enabling this capture without also re-enabling an odds feed would
  produce Pinnacle closes only if The Odds API is queried directly — which is
  what the capture does, so it is self-sufficient in that respect.
* `lm_sports_clv` still cannot hold a *bet*: that is what `lm_sports_clv_bets`
  is for, and no bet row has been written yet because zero bets exist.
* The `outcome_point` omission in the legacy unique key is documented, not
  fixed. Changing a unique key on a 10,101-row MyISAM table is a separate,
  irreversible-ish decision; the new writer sidesteps it by writing `h2h` only.
