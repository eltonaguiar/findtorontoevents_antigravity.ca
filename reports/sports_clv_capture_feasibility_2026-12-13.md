# Sports CLV closing capture — feasibility, measured

**Measured:** 2026-12-13 22:47–22:56 UTC (17:47–17:56 EST)
**Database:** `ejaguiar1_sportsbet` @ `mysql.50webs.com`
**Question the pre-registered test is blocked on:** can a Pinnacle no-vig close
be captured inside [kickoff−15min, kickoff], and for how many events can it not?

## Headline

| | before this work | after |
|---|---|---|
| Pinnacle rows in `lm_sports_clv`, all time (2026-02-11 → 2026-05-13) | **0** of 10,101 | 4, written in-window |
| rows observed inside [kickoff−15min, kickoff] | 8 of 10,101 (0.08%) | 4 of 4 new rows, at 14 min before kickoff |
| freshness gate (`rows in last 25h`) | exit **1**, 0 rows | exit **0**, 4 rows |

The test plan is no longer blocked at the data layer. It is blocked only on the
operator decision to leave the capture running (see §5).

## 1. The 24-hour probe (one measured day)

`workflow_dispatch`, `--report-only --look-ahead-minutes 1440`, run
[49175098554](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/49175098554).
All 11 sports polled for free; 7 Odds API credits spent.

| sport | events listed | events in window | with Pinnacle | captured | Pinnacle missing | not 2-way |
|---|---|---|---|---|---|---|
| basketball_nba | 5 | 3 | 3 | 3 | 0 | 0 |
| icehockey_nhl | 8 | 4 | 4 | 4 | 0 | 0 |
| americanfootball_nfl | 19 | 1 | 1 | 1 | 0 | 0 |
| basketball_ncaab | 26 | 5 | 2 | 2 | 3 | 0 |
| basketball_wncaab | 11 | 3 | 0 | 0 | 3 | 0 |
| soccer_epl | 21 | 1 | — | 0 | 0 | 1 |
| soccer_spain_la_liga | 21 | 1 | — | 0 | 0 | 1 |
| americanfootball_ncaaf | 48 | 0 | — | 0 | 0 | 0 |
| baseball_mlb / soccer_usa_mls / icehockey_sweden_allsvenskan | 1 / 0 / 0 | 0 | — | 0 | 0 | 0 |
| **total** | 181 | **18** | **10** | **10** | **6** | **2** |

**The real feasibility number: 6 of 18 in-window events (33%) had no Pinnacle
price at all, and 2 more are structurally outside the test.**

- The 6 missing are WNCAAB (3) and NCAAB (3): The Odds API does not carry
  Pinnacle on those books. That is a market-coverage fact, not a bug — and it
  is exactly the fact the pre-registration's V1 whitelist needs.
- The 2 rejected are EPL and La Liga, which are three-way 1X2 markets. A
  two-way no-vig close does not exist for them, so `main_line()` returns `None`
  rather than manufacturing a two-legged price out of a three-legged market.
- Usable share: **10 of 18 in-window events (56%)**, all of them NBA, NHL, NFL
  or NCAAB.

Every captured event landed both legs with real prices, e.g.

```
basketball_nba  2026-12-13 23:10Z  Chicago Bulls @ Houston Rockets
   Chicago Bulls    4.29   p_fair 0.2256
   Houston Rockets  1.25   p_fair 0.7744     (overround 3.3%)
icehockey_nhl   2026-12-13 23:10Z  NY Rangers @ Columbus Blue Jackets
   NY Rangers       1.82   p_fair 0.5357
   Columbus        2.10   p_fair 0.4643
```

## 2. The in-window write (the acceptance query)

Write mode, `--look-ahead-minutes 15`, dispatched at 22:55:04 UTC
([run 49175343592](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/49175343592)).
It caught the two 23:10 UTC games:

```sql
SELECT sport, home_team, away_team, outcome_name, opening_price, closing_price,
       closing_true_prob, commence_time, last_updated,
       TIMESTAMPDIFF(MINUTE, last_updated, commence_time) AS mins_before_kick
FROM lm_sports_clv WHERE bookmaker_key='pinnacle';
```

| sport | fixture | outcome | open | close | p_fair | kickoff | captured | min before |
|---|---|---|---|---|---|---|---|---|
| basketball_nba | Bulls @ Rockets | Chicago Bulls | 4.29 | 4.29 | 0.225632 | 23:10 | 22:55:04 | **14** |
| basketball_nba | Bulls @ Rockets | Houston Rockets | 1.25 | 1.25 | 0.774368 | 23:10 | 22:55:04 | **14** |
| icehockey_nhl | Rangers @ Blue Jackets | Columbus | 2.10 | 2.10 | 0.464286 | 23:10 | 22:55:04 | **14** |
| icehockey_nhl | Rangers @ Blue Jackets | NY Rangers | 1.82 | 1.82 | 0.535714 | 23:10 | 22:55:04 | **14** |

Every row is inside [kickoff−15min, kickoff], and each is one leg of a complete
two-way market, so `venue_check()` V5 has something in-window to read for the
first time.

`clv_pct` is `NULL` on these rows on purpose: it is computed from a *preserved
open* against a later close, and there has been no second snapshot yet. A zero
would claim the line did not move.

## 3. Events where the close is missing

Three different populations, and conflating them is how the old ledger looked
healthy:

| population | count | meaning |
|---|---|---|
| in-window events with **no Pinnacle price** | 6 of 18 | the book is not offered on that market (WNCAAB, NCAAB) |
| in-window events that are **not two-way** | 2 of 18 | EPL / La Liga 1X2 |
| legacy events in `lm_sports_clv` with **no Pinnacle close**, ever | **176 of 176** | every event the old pipeline ever recorded |

The last row is the important one. The legacy table reports 10,101 rows and
`closing_price IS NOT NULL` on all of them, because the close was written as a
copy of the open (5,515 rows are byte-identical). A `NOT NULL` check would have
called that table 100% complete.

## 4. Cost

| run | credits | what it bought |
|---|---|---|
| 24h probe, 11 sports | 7 | a full day of event coverage |
| 15-minute write tick | 4 | 4 events, 2 sports |

A tick only spends a credit for a sport that has an event inside the window,
so idle ticks are free. At a 10-minute cadence over a normal slate this is
roughly 20–40 credits/day, i.e. 600–1,200/month — **over** the 500/month free
tier if left on 24/7. That is why the capture now refuses to spend past
`--monthly-budget` (default 450) and meters every credit into
`lm_sports_credit_usage`, the same table `sports_odds.php` charges to.

## 5. What is still blocked, and on whom

* **The capture is off.** Both jobs are gated on the repository variable
  `SPORTS_CLV_CAPTURE_ENABLED`. Enabling it re-arms a writer for a product that
  was deliberately scrapped on 2026-11-28. That is an operator decision, not a
  code decision — one command:
  `gh variable set SPORTS_CLV_CAPTURE_ENABLED --body true`.
* **The account's monthly credit allowance is the binding constraint**, not
  coverage. Pinnacle is present on the four sports that matter for the test;
  keeping it captured for a month needs either a paid tier or a narrower sport
  list.
* **Zero bets exist**, so `lm_sports_clv_bets` is empty by construction. The
  table and the writer are ready; the test plan starts collecting the moment a
  bet is logged.
