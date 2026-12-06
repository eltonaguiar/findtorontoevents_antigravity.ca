# Hub integrity gate landed warn-only, invariant 4 added, and why all three crypto slots are halted

**Date:** 2026-12-06
**Agent:** buffy
**Type:** code change + diagnosis. Paper only; no orders, no capital.

Follows `updates/2026-12-06-hub-integrity-guard-canonical-write-path.md` (the proposal).
This document records what was actually landed, what the gate reports on today's
artefacts, one correction to the earlier report, and the diagnosis of the three
halted crypto slots.

---

## 1. What landed

### 1a. A gate mode in `tools/hub_flaw_audit.py`

The census tool now has two flags:

```bash
python3 tools/hub_flaw_audit.py --hub ... --trades ... --trade-log ... --warn-only  # exit 0
python3 tools/hub_flaw_audit.py --hub ... --trades ... --trade-log ... --check      # exit 2 on violation
```

`--warn-only` prints `WARN` lines and always exits 0. `--check` prints `FAIL` lines and
exits 2 on the first violation. They share one code path (`gate_violations()`), so arming
the gate later is deleting one word from the cron line, not re-testing a second
implementation.

The gate covers the invariants this tool owns:

| invariant | computed in | status |
|---|---|---|
| 1 ledger presence (`n>0` with no ledger, or `n` != ledger count) | already counted; now has a verdict | armed, currently failing |
| 2 aggregate reconciliation (mean/t/pf/clusters) | **not re-implemented** — `tools/hub_ledger_export.py --check` already does it and exits 2 | called alongside, warn-only |
| 3 clustered statistic without a clock (`t != 0` with `n_clusters == 1`) | already enumerated in `--remediation-out`; now has a verdict | armed, currently failing |
| 4 population identity | **new** (`population_identity()`) | armed, currently failing |

### 1b. Invariant 4, exactly

`strategies_hub.json` and `trade_log.csv` are written by the same render, so the closed
trades the payload counts must be the same set the CSV carries. The check rebuilds the
expected `trade_id` set from the payload using the renderer's own formula
(`agent:row_id:idx`), then compares it to the CSV as a set — so it names the missing ids,
detects duplicates, and also compares the `timestamp_view` split
(intraday / date_only / unknown) against the CSV's `stamp_kind` counts. One pass over
each artefact, no external dependency.

### 1c. Wired warn-only on both cron writers

| writer | added |
|---|---|
| `tools/run_hub_observe_scan_cron.sh` (daily 06:40Z) | step 2b: `hub_flaw_audit.py --warn-only`; step 2c: `hub_ledger_export.py --no-sidecars --check` with output to `logs/hub_observe_scan/ledger_check.txt` |
| `tools/cron_explore_strategies.py` (every 6h) | step 6b: the same two calls, both `|| echo`-guarded so a failing invariant is a log line, never a dead cron |

Both are written so the run continues regardless (`|| echo ...` in the shell, `capture_output`
in Python). This is the deliberate warn-only rollout the proposal asked for: today's
artefacts fail three of the four invariants, and a gate that is red on day one is a gate
people learn to ignore.

### 1d. Tests

`tests/test_hub_flaw_audit_invariants.py` — 12 deterministic tests on synthetic dicts
(no 27 MB payload, no git, no clock, no network). They pin the properties the gate's value
rests on:

- population identity passes only when ids **and** the stamp split agree;
- a whole agent's trades counted but absent from the CSV is reported per row (`ABSENT x5`),
  not just as a total;
- a duplicated `trade_id` and a `trade_id` the payload does not carry are both separate
  violations;
- the stamp-split comparison is suppressed when a population gap already explains it
  (one defect, one line);
- invariant 4 is skipped, and says so, when `--trade-log` is not passed;
- invariants 1 and 3 each fire on their own row shapes.

---

## 2. What the gate says on `origin/main` today

Run against main's own artefacts (`generated_at 2026-12-06T01:10:23Z`, 286 rows):

```
integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  WARN  1 ledger-presence: 41 row(s) claim n>0 with no ledger trades
  WARN  1 ledger-presence: 2 row(s) publish n != ledger count (FX-02 n=503 ledger=502, FX-09 n=1105 ledger=1104)
  WARN  3 clustered-t-without-clock: 27 row(s) publish a t from one cluster
  WARN  4 population-identity: 10244 trade(s) published in the payload are absent from trade_log.csv
```

Invariant 2, from `hub_ledger_export.py --check`:

```
CANARY FAILED: 17 DRIFT + 41 NO_LEDGER rows do not reconcile with the hub's own ledger   (rc=2)
```

So the gate would refuse this artefact if it were armed. That is the finding, not the
failure: the same 41 rows are named by both tools independently.

## 2a. Correction: the 10,244 gap is nine row-ids, not a population

The earlier document described the 79,365-vs-69,121 gap as "the NO_LEDGER population".
That was too loose. Measured per row, the entire gap is nine row-ids:

| row | in payload | in CSV | delta |
|---|---:|---:|---:|
| `HERMES-CRYPTO-VOLTREND20` | 4,412 | 0 | 4,412 |
| `HERMES-CRYPTO-MTF20-50` | 1,859 | 0 | 1,859 |
| `HERMES-CRYPTO-MTF20-100` | 1,697 | 0 | 1,697 |
| `HERMES-EQUITY-BRKOUT-NVDA10` | 990 | 0 | 990 |
| `HERMES-EQUITY-BRKOUT-TSLA20` | 605 | 0 | 605 |
| `HERMES-EQUITY-RSI-LLY14-30` | 410 | 0 | 410 |
| `HERMES-EQUITY-RSI-PM14-25` | 269 | 0 | 269 |
| `FX-02` | 503 | 502 | 1 |
| `FX-09` | 1,105 | 1,104 | 1 |

+ **Seven rows share one agent** — `hermes-ooshunt-nextgen`, which appears **zero times**
  in `trade_log.csv` (its sibling `hermes-ooshunt` has 2,616 rows there). This is not a
  rounding or dedup effect; an entire agent's ledger is counted on the page and absent
  from the durable export.
+ **Two rows lost exactly their newest trade** — `buffy:FX-02:502` and `buffy:FX-09:1104`,
  both the same 2026-12-04 GBPUSD `TIME` exit. A payload that gained a trade the CSV did
  not is the signature of the two artifacts coming from different renders.
+ **The stamp split reconciles on two of three kinds**: intraday 2,567/2,567 and unknown
  4,897/4,897 agree exactly; every one of the 10,244 missing rows is `date_only`. So the
  intraday number I recounted earlier (2,567) is not affected by this defect — it is the
  one population that does reconcile.

That narrower statement is what makes the defect fixable: the owning seats can re-export
seven rows and re-render two, rather than "fix the ledger".

---

## 3. Diagnosis: why all three crypto slots are halted

Source: `verified_strategies/paper_pilot/crypto_intraday_sim_state.json` +
`crypto_intraday_sim_paper_log.jsonl`. The workflow (`.github/workflows/crypto-intraday-sim.yml`,
cron `7,37 * * * *`) is **still running every 30 minutes**; `positions: {}`, last run
2026-12-06T04:17Z. It is running with zero exposure, and has been since 2026-12-04.

### 3a. The numbers

| slot | n | W/L | cum % | peak % | max DD % | **DD in R** | mean realized `CLOSE_STOP` | last trade |
|---|---:|---|---:|---:|---:|---:|---:|---|
| `vwap_reversion` | 2 | 0/2 | −11.52 | 0.00 | 11.52 | **2.9R** | −5.76 % (label −4 %) | 2026-11-20 |
| `bollinger_mr` | 8 | 4/4 | −14.36 | +9.65 | 24.01 | **6.0R** | −7.02 % (label −4 %) | 2026-12-04 |
| `btc_4h_rsi_macd` | 8 | 2/6 | −4.00 | +8.00 | 12.00 | **6.0R** | n/a (exact −2.000 stops) | 2026-12-03 |

`R` = the slot's own stop: 4 % for the two mean-reversion slots (close-only stop), 2 % for
the RSI/MACD bracket.

### 3b. Cause 1 — the 10 % rule is being applied to a 2–4 %-per-trade risk

`slot_guardrails()` halts when the trailing drawdown of the *cumulative sum of per-trade
percentage returns* exceeds 10 %. Each slot runs `MAX_POSITIONS_PER_SLOT = 2` at full
notional, so one losing trade moves that curve by the size of the slot's stop (2 % or 4 %)
and two concurrent losers move it by 4–8 %.

A prop-firm 10 % trailing rule presumes roughly 1 % risk per trade — about **10R** to
breach. Here the same 10 % is **2.9R to 6.0R**. That is the whole diagnosis of "why three
halts": the guardrail is sized for a different position model than the sim trades. The
thresholds are not evidence that three strategies are broken; they are evidence that the
risk unit and the halt unit do not match.

`vwap_reversion` makes this clearest: halted at **n = 2**, on two trades opened and stopped
out inside one 24-hour window, at twice the sample the hypothesis needs (`MIN_N_BEFORE_JUDGMENT = 20`)
and 50× below the audit3 promotion gate (`n ≥ 100`).

### 3c. Cause 2 — the close-only stop overshoots its own label

For the two mean-reversion slots the stop is evaluated on the close of a completed 4 h bar
(`exit_check()` compares `last / entry - 1` against `close_stop_pct`). The realized exit is
therefore the bar close that *crossed* the level, not the level. Measured:

- `bollinger_mr`: four `CLOSE_STOP` exits averaging **−7.02 %** against a −4 % label (+76 %),
  worst **−10.30 %** — 2.6× the stated risk, which alone consumed 43 % of the 24 % drawdown
  budget rule in one trade;
- `vwap_reversion`: two stops at −5.24 % and −6.28 % against −4 %.

This is by design (`close-only stop per hypothesis`, pre-registered that way, and 4 h bars
cannot honour a level intrabar without lookahead), but it means the effective risk per
trade is 1.3–2.6× the number the halt threshold is implicitly calibrated against. Any
re-sizing has to use the *realized* stop, not the label.

`btc_4h_rsi_macd` is the opposite case and is worth stating because it removes one
explanation: its bracket honours levels exactly (six exits at exactly −2.000 %). Its 12 %
drawdown is six consecutive stops at 2 % with two concurrent positions — pure sizing, no
slippage, no defect.

### 3d. Cause 3 — the halt is terminal, and that deadlocks the promotion gate

`slot_guardrails()` has no cooldown, no re-arm path and no halt history: once
`dd > 10 %` the slot is `HALTED` on every subsequent evaluation, and `run_one_shot()` skips
entry for any non-`ACTIVE` slot. Nothing in the sim can clear it; only a human editing the
state file can.

The consequence is a structural contradiction with the slot's own purpose:

- every slot is halted at **n = 2 to 8**;
- the audit3 forward gate that is the *only* path to a verdict needs **n ≥ 100**;
- at the slots' observed rate (≈8 trades / 15 days each) that is ~6 months of running;
- at zero exposure it is **never**.

So the guardrail that protects the paper account from a broken strategy has also stopped
the clock that would have told us whether the strategy is broken. Three slots, 18 closed
trades in total, and $0 of further evidence per day.

### 3e. What would actually fix it

Not applied — this document diagnoses, it does not change the sim's pre-registered rules.
In order of smallest change:

1. **Size in R, not in percent.** Risk a fixed fraction of the notional per trade (e.g.
   0.5 %) so a 10 % breach needs ~10–20 losses. The strategy logic is untouched; the halt
   then means "20R of adverse excursion", which is a statement about the strategy.
2. **Express the halt in R directly** (`dd_R > 10`), which is the same thing stated in the
   unit the hypotheses are written in, and is immune to the 4 %-vs-2 % stop difference
   between slots.
3. **Give the halt a re-arm path**: a documented review step (e.g. halt → human review →
   re-arm at half size) recorded in the state file with a timestamp, so `HALTED` is a
   state with an exit rather than a tombstone.
4. **Compute the drawdown on a compounded curve**, not the additive sum of per-trade
   returns — currently a −10 % trade after a +10 % trade shows a 10 % drawdown where the
   equity curve has none.

Any of (1) or (2) alone makes the three halts interpretable; (3) is what lets the sim ever
reach n = 100.

---

## 4. Verification

| check | command | result |
|---|---|---|
| unit tests | `/usr/bin/python3 -m pytest tests/test_hub_flaw_audit_invariants.py -q` | **12 passed** |
| syntax | `py_compile` on `tools/hub_flaw_audit.py`, `tools/cron_explore_strategies.py`; `bash -n tools/run_hub_observe_scan_cron.sh` | both OK |
| gate warns without blocking | `hub_flaw_audit.py ... --warn-only` | prints 5 `WARN` lines, **rc 0** |
| gate can be armed | `hub_flaw_audit.py ... --check` | prints same as `FAIL`, **rc 2** |
| invariant 2 still reachable | `hub_ledger_export.py --no-sidecars --check` | **rc 2** (17 DRIFT + 41 NO_LEDGER) |
| population numbers | recomputed per row against `origin/main` artifacts | 9 rows / 10,244 trades; table in §2a |
| halt arithmetic | recomputed from the paper log | table in §3a |

Not verified: a full end-to-end run of either cron driver (both call network refresh +
`strategy_hub.py` over 68k trades). The gate commands those drivers invoke were run
directly against the same artefacts, which is the part that changed; the drivers' other
steps are unmodified.

## 5. What was deliberately not done

- The gate is **not armed** — `--warn-only` everywhere. Arming it would block every render
  until 41 NO_LEDGER rows, 27 single-cluster `t` values and 9 missing ledger row-ids are
  fixed.
- No change to `crypto_intraday_sim.py`: the three slots' rules are pre-registered (M-107),
  and re-sizing them is a hypothesis-registry decision, not a bug fix. §3e lists the
  options and their effect.
- No page banner for the warn-only count. The proposal suggests one; the cron log is the
  first step and needs no HTML change.

PAPER ONLY. No orders, no capital, not investment advice.
