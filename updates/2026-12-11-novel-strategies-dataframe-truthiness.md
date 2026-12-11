# 2026-12-11 — `novel_strategies` frame selection raised "truth value of a DataFrame is ambiguous"

## What was broken

`alpha_engine/novel_strategies.py` selected frames with `or`:

```python
btc_df = data.get("BTC-USD") or data.get("BTCUSDT")
```

`or` evaluates `bool()` on its left operand to decide whether to fall through. When
`BTC-USD` **is** present, that is `bool(DataFrame)`, which pandas defines as an error:

```
The truth value of a DataFrame is ambiguous. Use a.empty, a.item(), a.any() or a.all().
```

So the branch that was supposed to use the good frame raised instead. Four call sites
were affected: `btc_df` in `vrp_signal`, `stablecoin_flow_onchain`,
`correlation_breakout`, plus `eth_df` in `stablecoin_flow_onchain`.

Evidence: alpha-engine run
[48762052100](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48762052100)
(10:16Z) logged the ambiguous-truth error for `vrp_signal` and
`correlation_breakout`, and `##[error]27 of 452 strategies failed`. This is a code
defect, distinct from the Binance `HTTP 451` egress geo-block in the same run — the
geo-block would not have cleared on its own either, but this one is ours.

## What changed

Added `_pick_frame(data, *keys)`: returns the first key that is present **and**
non-empty, without ever calling `bool()` on a DataFrame. `None` for missing keys and
`empty` frames are skipped, so the fall-through semantics are unchanged.

All four sites now call it. Net diff: one new helper, four one-line call-site changes.

## How it was verified

- `python3 -m py_compile alpha_engine/novel_strategies.py` — passes.
- PR #2162 checks: `f821`, `PBO / CPCV / DSR Gates`, `walkforward-gate`,
  `Tribunal Runtime Gate`, `Validation Gates (P0.0h)`, `guard`, `gate`,
  `Gitleaks PR diff scan`, `conflict-marker-scan`, `runs-for-real` — all success.
- **Not verified against live data.** The escaping behaviour needs a populated
  `BTC-USD` frame, which the hosted runner cannot fetch while Binance returns 451.
  The next scheduled `alpha-engine` run is the real test: `[novel/vrp_signal]` and
  `[novel/correlation_breakout]` should stop appearing in the failure list even if
  the geo-block keeps the workflow red on other strategies.

## Residual, not fixed here

`27 of 452` will not reach 0 from this alone. The dominant remaining cause is the
`451`/geo-403 on the runner egress, which is a hosting/product decision (proxy,
alternative venue, or classifying geo-block separately from data failure), not a
patch in this file.
