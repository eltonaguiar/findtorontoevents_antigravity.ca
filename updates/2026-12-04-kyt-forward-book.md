# Forward paper book for KYT-01..04

Date: 2026-12-04. PAPER ONLY. Nothing here is a pick, a signal or a promotion.

## The ask, and the honest ceiling

"Start a forward paper book for KYT-01..04 so their status can leave backtest
tier." The first half is doable; the second half cannot be done today without
lying, so this note states the arithmetic rather than a promise.

The hub's status ladder (`tools/strategy_hub.py: ladder()`):

| status | requires |
|---|---|
| CANDIDATE | n ≥ 30, net > 0 after cost, t ≥ 2 |
| FORWARD | n ≥ 100, net > 0 after cost, t ≥ 2, PF ≥ 1.2 |

and it additionally refuses `FORWARD`/`PROVEN` on any row whose evidence is
purely `tier: BACKTEST` — a bar replay caps at CANDIDATE no matter the t-stat.
So leaving backtest tier needs **≥100 closed forward trades**, and the measured
forward signal rate for these rules is ~19/year (KYT-01) to ~15/year (KYT-04)
across BTC/ETH/SOL. That is a **4-5 year** clock. The KYT rows therefore keep
the BACKTEST label, because that is what their evidence is.

What can be built now is the clock: a pre-registered forward book that starts
today, counts honestly, and is already wired into an hourly job.

## What existed, and why I extended it instead of inventing a book

`docs/strategy_hub/preregistrations.json` + `tools/hub_prereg_forward.py` is the
repo's sanctioned forward machinery: rules are filed with params, universe,
`forward_start` and a gate **before** the forward bars exist; the runner counts
only entries strictly after `forward_start`, writes
`docs/strategy_hub/prereg_forward.json`, and the hub renders it in a panel that
states it never promotes. `.github/workflows/strategy-hub-db-publish.yml` already
runs it hourly (`cron: 25 * * * *`) — so registering a test needs no new cron.

The runner hard-refused every family except `z_fade`, so it could not measure a
breakout rule. Changes:

1. **`family: kyt_breakout`** in `tools/hub_prereg_forward.py`. It imports
   `ta_candle_sweep.indicators` and `ta_candle_sweep.backtest` — the *same* code
   that produced the KYT evidence, not a re-implementation — and restricts
   entries to signal bars after `forward_start` via a new `start=` argument
   (default `None`, so every existing backtest call is byte-identical).
2. **`_check_kyt`** refuses a registration whose `hold`/`stop_atr` differ from
   the measured rule's, so a params typo cannot quietly register a lookalike.
3. **Per-family Bonferroni.** `trials` used to be `len(all tests)`, which would
   have silently raised the *already-running* z-fade gate from 2.24 to ~2.64 the
   moment four crypto tests were added. Corrected to per-family counts: z-fade
   stays at 2.24, KYT gets its own bar.
4. **Caveats are generated from the tests actually in the file** instead of
   hardcoding "two tests of one family ... 3 bps ... HERMES-02 engine".
5. **`hub_variation_lab.fetch(volume=True)`** with its own cache namespace —
   KYT-04 needs `Volume`, and reusing a volume-less cache file would have
   silently zeroed the signal. The KYT frame loader refuses a frame without it.
6. **Closed-trade shape normalisation** (`side`, `exit_reason`, `tier:
   PAPER_FORWARD`): `sweep` speaks `direction`/`exit`, and the hourly
   `--publish-db` step would otherwise write rows with blank side/exit.

## The four registered tests

`forward_start = 2026-12-04`, `registered_at = 2026-12-04T12:00:00Z`, cost 20 bps
round trip, universe BTC-USD/ETH-USD/SOL-USD.

| id | rule | hold | stop | in-sample n | mean net | t | PF |
|---|---|---|---|---|---|---|---|
| KYT-01 | keltner_up_h10 | 10 | 2.5×ATR | 289 | +4.83% | 4.84 | 2.31 |
| KYT-02 | donchian20_h10 | 10 | 2.5×ATR | 273 | +4.95% | 4.66 | 2.40 |
| KYT-03 | bb_break_up_h10 | 10 | 2.5×ATR | 246 | +5.02% | 4.70 | 2.48 |
| KYT-04 | vol_break_h10 | 10 | 2.5×ATR | 157 | +6.07% | 4.12 | 2.77 |

Window 2014-11-13..2026-09-29, 20 bps round trip. These numbers came from the
same script that wrote them, not retyped: the registration reads
`evidence` out of `docs/strategy_hub/submissions/buffy_ta_sweep.json` and files
`in_sample` from it with an explicit "selection only, not evidence" basis.

**Gate:** n ≥ 100 closed forward trades, mean net > 0 after cost, PF ≥ 1.2, and
**|t| ≥ 3.02**. That last number is the H-301 battery's own Bonferroni bar for
146 (rule, class) cells; the 4-test family bar (2.50) is *weaker* and is
deliberately not used. These four rules are survivors of a 146-cell search, so
pretending they are a clean family of four would be the selection trap that file
exists to prevent.

## Verification actually run

- `python3 -m py_compile tools/hub_prereg_forward.py tools/hub_variation_lab.py tools/ta_candle_sweep.py` — OK.
- `python3 tools/hub_prereg_forward.py --check` — `prereg OK: 6 test(s)`.
- `python3 tools/hub_prereg_forward.py` — writes `prereg_forward.json`; all four
  KYT tests report `n=0 ... INSUFFICIENT_N (0/100)`. n=0 is the *correct* value
  today: `forward_start` is today, so no bar is strictly after it yet.
- **Wiring proof (the check that matters, because n=0 is indistinguishable from
  dead code):** re-running the same measurement with `forward_start=2026-01-01`
  produced KYT-01 n=19, mean +1.03%, PF 1.37, first 2026-01-15, last 2026-10-02,
  no fetch errors; KYT-04 n=15, mean +2.56%. The gate correctly still said
  `INSUFFICIENT_N (19/100)`.
- **Publish-shape proof:** a real forward KYT trade passed through
  `strategy_hub._trade_row` yields `row_id=KYT-01 side=LONG exit_reason=TIME
  tier=PAPER_FORWARD entry_utc=2026-01-06 net=1.5865` with no blank critical
  fields.

## Limitations

- The book is a **stateless replay**, not a mutable position ledger: entries and
  exits are re-derived from bars on every pass. That makes it idempotent and
  impossible to retrofit, but it also means a vendor bar revision can rewrite a
  forward trade. Noted as a caveat in the generated file.
- Open legs are reported (`open_positions`) but never counted in `n`; a position
  that is open today contributes nothing to any statistic.
- `docs/strategy_hub/strategies.html` was not regenerated here (it is a 16 MB
  generated artifact and this checkout is a stale branch). The next
  audit/hub cron run renders the new prereg panel; the runner and registry —
  the parts that count — were executed and verified above.
- Promotion, if the gate ever passes, is still a human edit: the KYT submission's
  evidence would have to become forward-only, and the hub labels mixed
  backtest+forward evidence as "tier unstated (MIXED)".
