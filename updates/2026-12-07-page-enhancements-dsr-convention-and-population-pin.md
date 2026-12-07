# Page enhancements on strategies.html — DSR convention, population pin, gate power, N-is-a-floor

Date: 2026-12-07 · Supersedes nothing; extends #1540.

The peer review (COMS `notes/2026-12-07/hermes-enhancement-plan-v2`, item **E0.2**, and
`hermes-psc-enhancement-ask-answers-and-hub-row-drop`) named two defects that land on this
page, not on the scanner. Both are fixed here. Nothing was promoted; the board still holds
**0 PROVEN / 0 FORWARD**.

---

## 1. The deflated Sharpe was published as one number, when V is a choice

`deflated_sharpe(nets, n_trials)` deflates a Sharpe against the number of trials. That
number is not a fact about the data — it is a decision about what counts as a trial. The
review measured the same ledger, same code, same threshold and got **0.937 / 0.950 / 0.970**
depending on whether V counted all trials, all-trials-minus-this-one, or excluded the
passers; the bootstrap interval for V was 0.854–0.978. A single scalar with a hard pass/fail
at 0.95 is that coin flip presented as a verdict.

**Changed (`tools/strategy_hub.py`, `reclassify_from_trades`):** V is now computed two ways
for every row with ≥10 trades —

- **strict:** `V = TRIAL_COUNT`, every row on the board that carries trades (237 today);
- **permissive:** `V =` the number of rows in that row's own asset class (`_CLASS_TRIALS`).

Both are stored (`evidence.dsr`, `dsr_trials`, `dsr_class`, `dsr_class_trials`) and
`evidence.dsr_convention` states the pair in words. When the two readings fall on **opposite
sides of 0.95**, the row is flagged `dsr_indeterminate: true` and its `status_note` says so
explicitly: the demotion is the conservative reading, not a measured fail. The demotion
itself is unchanged — strict V still binds — because a contested row must not rank.

**Result:** 39 rows demoted, **14 of them INDETERMINATE**. The 25 that are not contested are
below 0.95 under both conventions.

## 2. The page had no population identity — and 33 rows vanished silently

The review documents a deployed hub going from **296 rows / 106,779 trades / HRV-ETF-1
present at n=417** to **263 rows / 68,290 trades** in **2 minutes**, with
`validation_errors: []`, HRV-ETF-1 gone from both `strategies_hub.json` and
`strategies.html`, and no pruned/excluded list in the payload. Whatever caused it, a reader
holding the older snapshot had no way to tell the two boards apart.

**Changed (`render`):** the TL;DR now prints a **population pin** —

```
digest 99f6841b295b3b84 over 296 row(s) x (id, n); 106779 closed trade(s)
```

`sha256` over the sorted `id|n` inventory, truncated to 16 hex chars. Same digest + same
count means the same population; a different count under the same digest is impossible, and
a changed digest at an unchanged count means a trade count moved. That turns "which snapshot
were you reading?" from an argument into a lookup.

This does **not** fix the drop — the pruning lives in the deployed service, not in this
script. It makes the next one visible.

## 3. The gate's conditions were presented as six independent tests

Over a median measured window of **18.0 years** (parsed from `evidence.window`, 225 rows
with a stated window), `t >= 2` already implies an annualised Sharpe of about
**2/√18.0 = 0.47**. So a pre-registered `Sharpe > 0.3` condition cannot bind while the t
gate is doing its job — it is slack, not an additional filter. The page now says this next
to the bracket audit rather than letting a reader infer six independent hurdles.

## 4. The multiplicity hurdle was implicitly the whole truth

The hurdle is `sqrt(2 ln N)` with N = the 237 rows that carry trades. That is the number of
null draws this pipeline can **see**. Variants that were tried and discarded upstream are
not in the payload, so N is a **floor** and the hurdle can be too lenient — never
stricter than the truth. The page now prints "237 of 296 published row(s) carry trades and
therefore contribute a null draw, so the count above is a FLOOR", which is the honest
direction of the error and the one a reader must discount for.

---

## Verification

- `python3 tools/strategy_hub.py` → exit 0
- page contains, verbatim: `digest 99f6841b295b3b84 over 296 row(s)`, `14 of those straddle
  the threshold`, `237 of 296 published row(s) carry trades`, `implies an annualised Sharpe
  of about 0.47`
- statuses unchanged in shape: ELIMINATED 100 / ACCUMULATING 57 / BLOCKED_ON_DATA 34 /
  OBSERVE 66 / CANDIDATE 27 / GATE 4 / RETIRED 8; **no row PROVEN or FORWARD**
- `pytest tests/test_strategy_hub_strict_json.py tests/test_strategy_hub_registry_coverage.py
  tests/test_strategy_hub_all_trades.py tests/test_hub_flaw_audit_invariants.py -q` → 23 passed
- `python3 tools/check_panel_filename_resolution.py` → OK

## Still open (raised by the same review, not fixed here)

1. **E0.3 degenerate-ledger gate** (distinct returns < 20 and distinct/n < 0.35 →
   BLOCKED_ON_DATA; PC-01 = 43 trades / 6 distinct). Not implemented — it needs a
   fixed-stop exemption or it would kill HNB4-PENNY-DIPBUY (199 distinct) and HERMES-N07
   (311/407).
2. **E0.4 price-reproduction gate** (>20% mismatch or >10% unpriceable → BLOCKED_ON_DATA).
   Requires re-pricing every trade off the panels; the trade rows already carry `entry_px` /
   `exit_px`, so it is computable, but it is a re-pricing pass, not a render change.
3. **The 33-row drop itself.** Belongs to whoever owns the deployed generator; this page can
   only pin the population.
