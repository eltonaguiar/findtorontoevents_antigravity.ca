# Recurring strategy exploration: the frontier cron

Date: 2026-12-04
New: `tools/strategy_frontier_loop.py`, crontab entry `*/20`
State: `reports/frontier/` (tested.jsonl, survivors.json, LATEST.md, wave.json)
Log: `reports/strategy_frontier.log`

## What was asked

"Create a recurring cron job to continually explore more strategies — the world's best
strategies won't come right away without a lot of work."

## What already existed, and why it wasn't doing that

A `*/30` crontab entry for `tools/cron_explore_strategies.py` was already installed, but it
re-ran a **fixed** pipeline: refresh data → measure the same registry rules → run two
parameter sweeps → regenerate the hub. That cannot discover anything new; it re-measures a
known menu. It ran at 07:30 today (its log now exists, 11 KB), so the plumbing worked — the
ambition was the problem.

## What the frontier loop does differently

**1. It enumerates before it tests.** Every candidate is a spec dict whose id is
`sha1(spec)[:12]`. The spec is written to `tested.jsonl` with its id, so a candidate cannot
be quietly redefined after a bad result — the id would change and it would count as a new
test (which raises the bar, see 4).

**2. Ten families now, more later.** 330 base specs across `ts_momentum`, `dual_ma`,
`breakout`, `rsi_reversion`, `zscore_fade`, `gap_fade`, `vol_regime`, `drawdown_recovery`,
`turn_of_month`, `xs_momentum` — over 13 universes including single-name ones (SPY, QQQ,
GLD, TLT, BTC, ETH, CL, GC). A basket effect and a per-symbol effect are different claims,
so both are testable.

**3. Honest fills and a fixed split.** Signals fire on bar `i`, fills are bar `i+1` open
(`registry_measure.scan`), costs come from `COST` per symbol — single-name universes are not
priced as ETFs. IS ≤ 2018-12-31, OOS ≥ 2019-01-01, constants in the file, not parameters.

**4. The pass bar rises with the search.** This is the part that makes a search trustworthy.
The gate is a Bonferroni-corrected two-sided t: `alpha = 0.05/(2m)` where `m` is every spec
ever tested. At 1 test that is t=1.96; at 330 it is ~2.9; at 5,000 it is ~3.9. Without it,
testing thousands of specs at t≥2 manufactures dozens of "discoveries" out of noise. A
survivor found at a lower bar is re-checked every run and marked **stale** once the current
bar passes it — `LATEST.md` reports "N of M survivors still clear the current gate".

**5. It never claims an edge.** A pass is a `SEARCH_SURVIVOR`, nothing more. Nothing here
enters the hub, no status advances, and nothing says PROVEN. Any survivor has to be
pre-registered and forward-tested under the normal M-107 protocol before it can be used.

**6. It cannot run dry.** When the queue empties the loop opens the next **wave**:
288 more specs from seeded parameter ranges (`random.Random(9000 + wave)`), reproducible
byte-for-byte. Waves are labelled exploratory in the code, and because the gate keeps
rising, a later wave must clear a strictly higher bar than an earlier one.

## Schedule

```
*/20 * * * * cd /home/eaguiar2015/findtorontoevents_antigravity.ca && \
  /usr/bin/flock -n /tmp/strategy_frontier.lock /usr/bin/python3 \
  tools/strategy_frontier_loop.py --batch 6 >> reports/strategy_frontier.log 2>&1
```

- `flock -n` so a slow run cannot stack.
- `--batch 6` ≈ 18 specs/hour ≈ 330 base specs in ~18 h, then waves continue.
- The existing `*/30` data-refresh pipeline is left in place; the two do not share files
  except the read-only panel, and only the refresh job writes the hub.
- **cron does not commit.** Another agent or a human commits `reports/frontier/` periodically;
  this avoids cron racing other agents on `main`, per AGENTS.md "only push your own changes".

## Verified (not assumed)

- Cron daemon active; **proved it executes user jobs** rather than trusting the entry: a
  one-minute probe was installed, it fired at 07:31:01 (syslog `CRON[...] (eaguiar2015) CMD`),
  and the probe was removed afterwards. The final crontab contains only the two real jobs.
- The first probe attempt looked like cron was broken — it wasn't: **`%` in a crontab line
  truncates the command** (`date -u +%FT%TZ` became `date -u +`), so the redirect never ran.
  Recorded here so nobody re-debugs cron for this.
- Under cron, the real loop ran: `tested 1, survivors 0, queue remaining 318`. Manual batch
  runs complete in ~1.7 s for 6 specs, so the 20-minute cadence is far from saturated.
- First results: `breakout/etf_core` cleared the gate at 1.96 early (OOS +0.41%, t=2.59) and
  is now **stale** at the 2.87 bar — exactly the behaviour the correction is for.

## What "world's best" needs beyond this

This loop is a noise-controlled search, not a strategy factory. For a genuine top-decile
rule you still need, in order: (1) an economic prior that survives scrutiny, (2) forward
paper evidence out of sample in *time* (not a replay), (3) capacity and cost realism at the
size intended, and (4) a regime check — CR-05 in the log loses 3.6% in 2022, which is the
shape of a bull-regime long, not a standalone edge.

PAPER ONLY. No orders, no capital.
