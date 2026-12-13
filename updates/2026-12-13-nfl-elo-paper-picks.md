# 2026-12-13 — NFL Elo paper picks (for /live-monitor/sports-betting.html)

## What this adds

`live-monitor/data/nfl_elo_picks_2026-12-13.json` — the first NFL slate produced by a
transparent, reproducible model, intended to be rendered on the sports-betting page or
ingested into the `lm_sports_bets` paper ledger.

It is **data only**: no page markup changed, no ledger rows written. The live ledger is
written through `live-monitor/api/sports_bets.php`, which is gated behind `ADMIN_API_KEY`,
so landing these as paper tickets is a separate decision for the owner.

## Model

`nfl_elo.py` — Elo over the 2026 season (K=20, home-field 55 Elo ≈ 2.2 pts, spread =
elo difference / 25), rebuilt from ESPN results each run.

Walk-forward validation (each game predicted only from earlier weeks, n=194):

| metric | value |
|---|---|
| mean absolute error vs actual margin | **10.06 pts** |
| correlation(predicted, actual margin) | **0.373** |
| straight-up accuracy | **59.8%** |

**What this does not prove:** no historical closing-line data was available, so the
model is *unproven against the spread*. The 59.8% straight-up figure is not an ATS
claim.

## Selection rule (fixed before the slate)

Bet the side where the Elo line differs from the DraftKings line by **≥ 4.5 points**.
Flat 1 unit. Paper only.

## Picks

| game | market | Elo says | pick | cushion |
|---|---|---|---|---|
| CHI @ MIA | MIA +16.5 | MIA +9.0 | **MIA +16.5** | 7.5 |
| NYG @ SEA | SEA −9.5 | SEA −3.1 | **NYG +9.5** | 6.4 |
| HOU @ WSH | WSH +3.0 | WSH −2.1 | **HOU −3.0** | 5.1 |
| PIT @ JAX | JAX −6.5 | JAX −1.9 | **PIT +6.5** | 4.6 |

Near misses excluded by the rule: LAC @ LV (4.4), ATL @ CLE (3.3).

## Verification

- Lines pulled from the ESPN scoreboard API (provider DraftKings) at 2026-12-13 12:54 ET.
- Elo ratings and edges regenerated at 13:47 ET; the earlier run had a spread-sign bug
  (an away favourite was parsed as a home line, manufacturing a fake +25.5 point edge) —
  fixed before these picks were produced.

## Grading

Settle against the closing line, one row per pick, win/loss/push, flat stake. Do not
back-fill a missed week.
