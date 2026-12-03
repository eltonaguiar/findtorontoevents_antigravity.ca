# Forward gainer reference-price prototype

The existing exploratory gainer scanner compares features with the same price
window used to select gainers. That descriptive analysis cannot establish a
forecast or forward trading performance.

`tools/forward_gainer_poc.py` provides an opt-in, single-cohort forward
experiment using the existing hourly paper universe and market-session rules.
It freezes a plan and complete class-level five-minute feature snapshots,
selects each class's largest past-hour gainer, and only uses a subsequent
one-minute bar for entry. A class with missing, stale, gapped or
noncontemporaneous feature data has no selected position. Each universe member
is also tracked as a same-window reference control. A comparison is reported
only when every control closes on the same entry and exit timestamps.

The input and output are provider reference closes, **not executable fills**.
The selection is a continuation hypothesis, not a prediction made before the
original gain. The universe contains only three instruments per supported
class. Exit is time-based after one hour; there is no TP/SL, verified bid/ask,
borrow, portfolio accounting, scheduler or production deployment. Costs are
the existing trial's assumptions, not measured execution costs. Missing or
late observations are unavailable; they are not replaced with hindsight fills.
No new historical backtest was run.

Start a cohort in a **new** directory:

```sh
python3 tools/forward_gainer_poc.py start /absolute/path/to/new-cohort
```

After the first eligible entry minute completes, and again after the one-hour
exit minute completes, run:

```sh
python3 tools/forward_gainer_poc.py advance /absolute/path/to/new-cohort
```

Run `advance` promptly: a required bar observed more than three minutes late
is recorded as unavailable, not an execution. Inspect `plan.json` and
`state.json`; incomplete control coverage is explicitly unavailable. A caller
must schedule these advances; the script does not do so on its own.

Verification:

```sh
python3 -m pytest -q tests/test_forward_gainer_poc.py tests/test_hourly_bracket_trial.py tests/test_hourly_market_exercise.py
```

Result: 36 passed.
