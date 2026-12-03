# Hub: intraday-stamp view, MySQL publish, HERMES-02 three-pair rebuild (2026-12-03)

Three changes to `tools/strategy_hub.py` and the submissions it reads. All verified;
commands and observed output are at the bottom.

## 1. Intraday vs date-only stamps are now separate, filterable views

**What was wrong.** Every closed trade carried `entry_utc` / `exit_utc`, but a daily
bar only knows a date and the hub normalised that to `00:00 UTC`. The page counted
those rows with `.endswith("00:00")` for a footnote and nothing else: an intraday
question ("did the stop fire at 09:31 or 15:55?") could not be separated from a row
whose "time" was a bar stamp. Mixing them in one count let a daily-bar row look like
it had a fill time.

**What changed.**
- `_stamp_kind(*vals)` classifies each trade `intraday` (real hour/minute) /
  `date_only` (both stamps at 00:00) / `unknown` (unparseable).
- `_trade_row` carries `stamp_kind`; `trade_log.csv` gains it as a column (appended,
  so existing column order is preserved).
- `_timestamp_view(recs)` adds `timestamp_view` to `strategies_hub.json` with board
  totals and a per-strategy breakdown (`strategies_with_intraday` included).
- Each strategy row gets `data-stamp` = `intraday` / `daily` / `mixed` / `none`, and
  each strategy's drill-down shows `stamp_mix`.
- The page has three filter buttons (`all` / `intraday clock` / `date-only daily
  bars`) that filter **both** the strategy table and the closed-trades table, plus a
  `stamp` column in the closed table and the drill-down trade table.
- The footnote now says the 00:00 stamp is a bar stamp, not a fill time.

**Observed.** 6,580 closed trades: **1,001 intraday, 5,579 date-only, 0 unknown**,
across 21 strategies with at least one intraday trade (HERMES-05/06/07 on 4h crypto
bars, FU-02 on intraday futures, theorylab and copilot rows).

## 2. Closed trades and open picks publish to MySQL

**What was wrong.** `trade_log.csv` is a file inside one worktree, so "what did row X
trade" required that checkout. No SQL surface existed.

**What changed.** `python3 tools/strategy_hub.py --publish-db` upserts:
- `strategy_hub_trades` — one row per closed trade, PK `trade_id`
  (`agent:row:index`), indexed by agent/row, symbol, stamp kind and exit time.
- `strategy_hub_open_picks` — PK `pick_key` (`agent:row_id:symbol:side`).

Credentials resolve through `tools/db_env.py` (canonical `DB_PASSWORDS_JSON` /
`.env.dbpw`, legacy env names last). No secret is printed. Both writes are
`ON DUPLICATE KEY UPDATE`, so the hourly publisher refreshes instead of duplicating.
First run: **6,580 trades, 0 open picks** (no row reports a `current_pick`).

Fixed during verification: `with conn:` in pymysql closes the connection on exit, so
the `finally: conn.close()` raised `Already closed` after a successful write. Replaced
with explicit `commit()` / `rollback()` and a single close.

## 3. HERMES-02 rebuilt on the three pairs with per-symbol t > 2

**What changed.** Kept only `EURUSD=X`, `GBPUSD=X`, `NZDUSD=X` (per-symbol in-sample
t 4.23 / 3.24 / 3.51) and re-measured the restricted ledger:

| ledger | n | mean net % | t | win % | compounded |
|---|---|---|---|---|---|
| original 7 pairs | 86 | +0.387 | 4.51 | 77.9 | +39.1% |
| three kept pairs | 41 | +0.574 | 5.90 | 85.4 | **+26.4%** |

The keep/drop table and both caveats are recorded in the submission under
`evidence.universe_selection`. The honest read: per-trade mean and t rise, **total
compounded return falls** because 45 trades are removed, and the three pairs were
chosen after seeing their own t on the same sample — so 5.90 is not a new
measurement and only a forward sample can price the choice. Status stays CANDIDATE
(n≥30, net>0, t≥2 either way).

## Also in this change

`docs/strategy_hub/submissions/copilot-gpt-6-luna-ml.json` was replaced with the
agent's recovered 18:38Z file (12 rows, 17 reference trades, statuses OBSERVE). The
hub was reading a 13,559 B n=0 copy; the recovered file is 33,419 B and validated
clean. Values are provider bar references, not executable fills — OBSERVE is correct.

## Verification

```
python3 -m py_compile tools/strategy_hub.py          # ok
python3 tools/strategy_hub.py --check                # 150 strategies, 6 agents, 0 errors
python3 tools/strategy_hub.py                        # wrote strategies.html + json
node --check /tmp/hub2.js                            # JS OK (extracted <script>)
csv: 6580 rows, {date_only: 5579, intraday: 1001}
DB : 6580 rows / 6580 distinct trade_id; per agent + stamp split read back
HERMES-02 in payload: CANDIDATE, n=41, mean +0.574, t 5.9, universe 3 pairs
```

## Limitations

- `00:00` is used as the daily-bar sentinel, so a genuine midnight trade would be
  classified `date_only`. No current source emits one.
- `strategy_hub_open_picks` is empty because no row reports an open pick.
- The page was rendered and its JS syntax-checked, not visually inspected.
- The DB write uses the environment's `ejaguiar1_stocks` credentials; if the publisher
  is run from CI it needs the same secret (`DB_PASSWORDS_JSON` or `DB_PASS_STOCKS`).

---

# Follow-up: page as a decision surface, variation lab, and the visual check

## Visual check (Chrome, 1500x1100, screenshots inspected)

The stamp chips render and work: `intraday clock (1001)` and `date-only daily bars
(5579)` are visible, the active chip is highlighted, and clicking each one filters the
closed table (12 intraday rows / 8 date-only rows) and the strategy table. Three real
defects were found and fixed:

1. **Net % printed raw**: `-1.095472853648749` in the closed table. Now 4 dp
   (`-1.0955`), same in the drill-down.
2. **Date-only filter showed an empty table**: the preview was `_recs[:12]`, and the
   newest 12 trades are all intraday today, so filtering to date-only hid every preview
   row with no explanation. The preview is now the newest **8 intraday + 8 date-only**
   rows, the label says so, and a yellow note appears if a filter ever hides all 16.
3. **Decision content buried**: the TL;DR sat below ELI5, the submission template and an
   open "how this page works" block. TL;DR now sits directly under the warning, the
   how-to is collapsed, and a **Path to real money** table follows it.

A fourth finding was environmental, not page-side: Chrome headless here hangs on
`http://127.0.0.1:8099` (even on a 183-byte page) and renders some multi-hundred-KB
pages as a uniform background. Screenshots were taken from a `file://` copy with the
page's own HTML/CSS/JS, which is the same document the server returns.

## Path to real money (new panel)

Per class, the row closest to the published FORWARD gate (most closed trades, ties by t)
with the exact gaps: trades still needed, t floor, PF floor, positive net. No row is at
the gate. Example gaps today: FUTURES `trend_vol_filter` n=527, t 3.27, PF 0.48 → PF is
the blocker; EQUITY `52w_high_breakout` n=216, t 2.67, PF 0.49; FOREX n=109, t 0.90.

## Variation lab (new: `tools/hub_variation_lab.py` -> `docs/strategy_hub/variations.json`)

Three families, each measured on its own universe, each re-priced at 2x cost, with the
trial count and the Bonferroni-style t printed:

| family | trials | gate t | best t | best variant | at 2x cost | passes |
|---|---|---|---|---|---|---|
| z_fade (HERMES-02) | 12 | 2.87 | 2.66 | lookback 200, threshold 1.0 | +0.774% | **no** |
| rsi2 (HERMES-01) | 3 | 2.39 | 0.74 | entry 5 | +0.006% | **no** |
| trend_vol (FU-06) | 8 | 2.73 | 2.32 | sma 100, no vol cap, n=148 | +2.035% | **no** |

So: **no tweak survives its own trial count.** The best z_fade tweak (t 2.66) is below
the 2.87 it must beat after 12 tries, and the trend_vol variants that look strongest on
mean are the ones with the fewest trades. The page says this in the panel instead of
ordering the variants by t and calling the top one a discovery.

Forward read on the same rules (bars after 2026-10-20): z_fade 0 closed / **6 positions
currently open**; rsi2 15 closed, -0.10%; trend_vol 3 closed, -9.10%. All
`INSUFFICIENT_N` — a first read, not proof.

## Hourly DB publisher (new workflow)

`.github/workflows/strategy-hub-db-publish.yml` runs at `:25` hourly and on dispatch:
checkout, `pip install pymysql`, then `python3 tools/strategy_hub.py --publish-db
--db-only`. `--db-only` stops before the page is rewritten, so CI never commits a
generated artifact and cannot create a push loop. Secrets: `DB_PASSWORDS_JSON`
(canonical) or the `DB_PASS_STOCKS` / `DB_HOST_STOCKS` / `DB_USER_STOCKS` /
`DB_NAME_STOCKS` fallbacks. Workflow YAML validated with `yaml.safe_load`;
`--db-only` exercised locally.

## Verification for this follow-up

```
python3 -m py_compile tools/strategy_hub.py tools/hub_variation_lab.py   # ok
python3 tools/strategy_hub.py --check      # 150 strategies, 6 agents, 0 errors
python3 tools/strategy_hub.py              # page 609,877 B, variants embedded
node --check /tmp/hub5.js                  # JS OK
python3 -c "yaml.safe_load(workflow)"      # workflow YAML ok
screenshots: top, money panel, variation lab, date-only filter -- all inspected
```

## Limitations

- The variation lab is a re-implementation of the rules, not the original engine; its
  absolute numbers differ from the hub's HERMES-01/02 ledgers by construction.
- Futures variants use yfinance daily `ES=F/NQ=F/CL=F/GC=F`, which is not the roll
  series FU-06 originally used.
- The forward windows are weeks long (n<30), so they can only say "not yet".
