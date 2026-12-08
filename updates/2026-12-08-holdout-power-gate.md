# HG-1: the holdout gate now says "not measurable" instead of "no edge" (2026-12-08)

## What was broken

The entry gate's holdout clause is `|t| >= min_t` on the last 30% of round trips
(`docs/strategy_hub/kyt_preregistrations.json`). Nothing in the registry said how many
holdout trades that clause needs, so the clause had two outcomes and both of them were
called FAIL. For a 224-trade rule a 70/30 split yields 67 holdout trades, and at C3
SPY-DIP-5D's in-sample effect a 67-trade holdout has **0.518 power** against the 2.24
bar - a coin flip. The gate reported FAIL and the reader inferred "no edge"; the correct
reading is "not measurable at this n".

```
C3 SPY-DIP-5D      n      t        bar    power at the in-sample effect
full sample        224    3.607    2.24   -
in-sample (70%)    157    3.488    2.24   -
holdout (30%)       67    1.400    2.24   0.518   <- a coin flip
```

n is the largest single driver of the collapse (46.7% of `dlog t` against 31.2% from the
mean and 22.1% from the sd), so the verdict was a statement about the test, not the rule.
Same class as TD-1: a statistic that reads objective while an undeclared parameter decides
its answer.

## What changed

* **`docs/strategy_hub/kyt_preregistrations.json`** - new `holdout_gate` block **HG-1**:
  `holdout_min_n: 100` (the same sample the forward gate already accepts),
  `power_floor: 0.80`, `max_holdout_n: 1000`, and three verdicts:
  **PASS** (bar cleared), **FAIL** (powered to resolve the bar and missed it),
  **UNDERPOWERED** (cannot resolve the bar at this n - UNKNOWN).
  `min_t_clause` states the bar is unchanged; `sizing_rule` states that UNDERPOWERED keeps
  `sizing_allowed` false. The reasoning (why a floor, why 100, why 0.80, why the ceiling
  exists) is recorded in the block, and the registry `note` records the change.
* **`tools/holdout_power.py`** - the classifier. Power is the non-central t survival
  function at the bar, evaluated at the **in-sample** effect: `T ~ nct(df=n-1,
  ncp=(mean/sd)*sqrt(n))`, `power = P(T >= min_t)`. Power at the holdout's own effect is
  reported but not used to classify - that would be circular (a small observed effect
  would always look underpowered and every failure would become "unknown"). It also
  publishes the required-n figures and a projection, and validates the registry block.
* **`tools/hub_trade_unit_rescore.py`** - the screen now **reads** its gate from the
  registry (it used to hardcode `min_t: 2.24`), refuses a registry without HG-1, and
  publishes `holdout_verdict`, `holdout_power`, `required_n` and `holdout_ceiling` for
  every candidate. `failed_requirements` now carries only measured misses;
  `blocked_requirements` carries the underpowered holdout with its required-n.
* **`tools/holdout_power_report.py`** + `docs/review_2026-12-08/holdout_power_gate.{json,md}`
  - the worked artifact: five cases that exercise the state machine (a cleared bar, a
  cleared bar on a holdout below the n floor, a FAIL at adequate power, a FAIL on the
  feasibility ceiling, and C3's own UNDERPOWERED holdout), each with its arithmetic; plus
  the three real candidates. The generator fails if the three states are not all reached.
* **`tests/test_holdout_power.py`** - 17 tests: the defect report's figures (power 0.518
  at n=67; n-at-bar 171.5), all three states, a zero-effect holdout at adequate power
  being FAIL rather than "unknown", UNDERPOWERED never sizing, the bar being read from the
  registry (a temp registry filing 3.0 turns the same t 2.5 from PASS into FAIL), the
  registry block's schema, and the committed artifact being current.

## What the three candidates become

| candidate | n_round_trips | holdout n | t_holdout | power | n for 0.80 power | holdout verdict | overall | sizing |
|---|---|---|---|---|---|---|---|---|
| C1 XS-MOM-7 | 139 | 42 | 1.789 | 0.150 | 298 | UNDERPOWERED | FAIL | false |
| C2 TSMOM-200 | 135 | 41 | 1.353 | 0.120 | 377 | UNDERPOWERED | FAIL | false |
| C3 SPY-DIP-5D | 224 | 67 | 1.400 | 0.518 | 123 | UNDERPOWERED | UNDERPOWERED | false |

C1 and C2 stay **FAIL** on measured lines (C1's DSR 0.143 at N=146 and -83.64% drawdown,
carried; C2's full-sample t 1.624). C3's only failed line was the holdout, so its label
becomes **UNDERPOWERED** - and it does not size.

## What this does not do

* It does not lower `min_t` for anyone: every verdict is scored against the filed bar,
  read at run time.
* It does not resurrect C3. At the in-sample n its observed holdout effect projects to
  **t 2.144 < 2.24**, and the row carries that projection (`holdout_ceiling`). More data
  at that effect would still miss the bar; UNDERPOWERED is UNKNOWN, not a path to PASS.
* It does not make "unknown" last for ever: an effect that even `max_holdout_n` cannot
  resolve is FAIL (`effect_below_resolution`), so a trivially small effect cannot sit in
  the gate as a permanent maybe.
* It does not touch the forward gate's `min_closed_trades`, any rule, parameter, universe,
  cost or `forward_start`.

## Re-run

```
python3 tools/hub_trade_unit_rescore.py           # re-scores C1..C3 with the three-state holdout
python3 tools/holdout_power_report.py             # writes the worked artifact
python3 tools/holdout_power_report.py --check     # artifact is current
python3 -m pytest tests/test_holdout_power.py -q  # 17 tests
```

Registry changes dispatch `fte-registry-changed` to the review repo, which repairs its
mirror from this file; HG-1 travels with it, so the mirror's screen reads the same floor.
