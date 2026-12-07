# Two ways a row was ranking on a number nobody could check

**Date:** 2026-12-06
**Branch:** `buffy/hub-headline-source-20261206`
**Main base:** `7da700a5ae0f` (the #1530 merge)

Both changes come from the same question asked four different ways: *is this pick
actually that good, or does it only look good because the number cannot be checked?*
Two paths let a row rank without defensible arithmetic.

---

## 1. A `t` that cannot be computed was ranking above a `t` that failed

### The defect

`clustered_stats()` correctly refuses to publish a t when every trade shares one
entry-date cluster — a t across one cluster is arithmetic, not evidence. So
`reclassify_from_trades()` sets `t = None`.

But `ladder()` then falls *through every t rung* and lands on `ACCUMULATING`:

```python
if n >= 300 and mean > 0 and t is not None and t >= 3 and pf >= 1.3: return "PROVEN"
if n >= 100 and mean > 0 and t is not None and t >= 2 and pf >= 1.2: return "FORWARD"
if n >= 30  and mean > 0 and t is not None and t >= 2:                return "CANDIDATE"
return "ACCUMULATING"
```

`ACCUMULATING` is a **rung above `OBSERVE`**. And because `falsifier_check()`
correctly reports `"t clause not evaluable (no admissible t: single entry-date
cluster)"`, the row's own kill switch never fires either.

Net effect: **losing the dates made a row safer.** A row whose t was measured and
came in at 0.13 ranked *below* a row that had no measurable t at all.

Three rows were reading that way:

| row | n | clusters | its own falsifier |
|---|---|---|---|
| `BOND_TIPS_BREAKEVEN_MOMENTUM` | 195 | 1 | `clustered t < 1.0 at n>=100` |
| `BOND_FOMC_RATE_DIRECTION_DRIFT` | 39 | 1 | `clustered t < 1.5 at n>=30` |
| `FOREX_ZSCORE_REVERSION` | 244 | 1 | `clustered t < 2 at n>=30` |

### The fix

Cap at `OBSERVE` when `t is None` and the ladder produced `ACCUMULATING`:

```python
if t is None and s["status"] == "ACCUMULATING":
    s["status"] = "OBSERVE"
    s["status_note"] = ("capped: no admissible t (%s) - a row whose "
                        "significance cannot be measured does not rank"
                        % (ev.get("t_source") or "no date stamp"))
```

Applied in **both** ladder call sites — `reclassify_from_trades()` and the
late-attach path at the second `ladder()` call — because a cap enforced in one path
is a cap the other path silently defeats.

A negative mean still eliminates: that test needs no t, and it is the only rung a
row with no admissible t can legitimately reach.

### What moved

18 rows changed status in the verification render. Every `→ OBSERVE` move is an
`n_clusters = 1` row:

```
BD-CREDIT-SPREAD-V2            ACCUMULATING -> OBSERVE   n=72    clusters=1
CR_BTC_DOMINANCE_ROTATION      CANDIDATE    -> OBSERVE   n=335   clusters=1
HERMES-CRYPTO-ALT-CROSS-MOM    ACCUMULATING -> OBSERVE   n=361   clusters=1
OPTIONS_VXX_CONTANGO_TREND     CANDIDATE    -> OBSERVE   n=136   clusters=1
PC-01                          ACCUMULATING -> OBSERVE   n=43    clusters=1
PC_JANUARY_MICROCAP            ACCUMULATING -> OBSERVE   n=11    clusters=1
VIX_MEAN_REVERSION_SPY         ACCUMULATING -> OBSERVE   n=16    clusters=1
LAB-MEMECOIN-oversold_rsi      ACCUMULATING -> OBSERVE   n=1     clusters=1
T-BOND-DURATION                ACCUMULATING -> OBSERVE   n=1     clusters=1
T-COMMODITY-02                 ACCUMULATING -> OBSERVE   n=1     clusters=1
T-EQUITY-01                    ACCUMULATING -> OBSERVE   n=3     clusters=1
T-ETF-01                       ACCUMULATING -> OBSERVE   n=2     clusters=1
T-FOREX-04                     ACCUMULATING -> OBSERVE   n=2     clusters=1
BOND_FOMC_RATE_DIRECTION_DRIFT ELIMINATED   -> OBSERVE   n=39    clusters=1
```

Post-condition, asserted in verification: **0 rows are `ACCUMULATING` with
`t is None`.**

### The one move that goes *up*, and why it is still right

`BOND_FOMC_RATE_DIRECTION_DRIFT` was `ELIMINATED` on the published page — because the
page's stale artifact carries `t = 1.25`, and `1.25 < 1.5` fired its falsifier. On the
current ledger that t **does not exist** (one entry-date cluster), so the falsifier
cannot be evaluated and the row cannot be shown to have failed.

It now reads `OBSERVE` — the "unmeasurable, do not rank" bucket — with
`status_note` saying exactly that. This is a loosening in rank order, and it is the
honest one: the hub should not keep a verdict it can no longer compute. Whether a
*previously* fired elimination should survive date loss is a real open question (it
needs the elimination persisted, which the render currently does not do). Logged, not
guessed.

---

## 2. A claimed `n` with no ledger was published as a measurement

### The defect

`INV-1 UNGROUNDED_N` was reporting **40 rows** publishing `n > 0` with no per-trade
rows — 16,758 claimed trades the published ledger does not contain. zoo's independent
review had flagged the same thing and recommended demoting them at ingest:

> "refuse/demote NO_LEDGER claims at ingest (19 rows / 16,758 claimed trades). The hub
> already says 'a number that cannot be re-derived from real bars is not a number' —
> apply it"

The hub was reporting the gap and then publishing the numbers anyway.

### The fix — `demote_ungrounded_claims()`

Runs before `apply_falsifiers()` in both the render path and `--check`, so no
threshold test ever executes on a number nobody can re-derive.

For a row with `n > 0` and no `evidence.trades`:

- the claim is **kept** under `evidence.claim = {n, mean_net_pct, t, pf, window}` so
  the page can still show what was submitted, and by whom;
- `n / mean_net_pct / t / pf` become `null`, so nothing is published *as* a
  measurement;
- `measure_note` states why, in the row's own record;
- status → `OBSERVE`, `status_source = "unverified claim - demoted to OBSERVE"`,
  `status_before_unverified` records what it used to claim.

**`ELIMINATED` and `RETIRED` are exempt.** A withdrawal is the submitter's own, and a
row killed on a claim we cannot check is not made safer by saying so.

### Grounding where it was possible

Two families could be grounded from their own code paths rather than demoted, so they
were — re-running the existing exporters against ledgers that already existed:

- `research/bond_forex_challenge/export_ledgers.py` → attached per-trade rows to **15
  rows** in `docs/strategy_hub/submissions/zooocode_bond_forex.json`
- `tools/hub_ta_ledger_export.py` → attached per-trade rows to **13 rows** in
  `docs/strategy_hub/submissions/hermes-ta-candle-survivors.json`

### Result

**INV-1: 40 rows → 2.**

The two left are both `ELIMINATED` and both deliberately exempt:

| row | n | status | why it stays |
|---|---|---|---|
| `PC-11_rsi50` | 3,431 | ELIMINATED | killed on a submitted aggregate; stays killed |
| `FX-02-FULLHIST` | 502 | ELIMINATED | same |

`HERMES-02-RULE` — the row this was explicitly asked about — is now:

```
status  OBSERVE
n       None
claim   {n: 1631, mean_net_pct: 0.0492, t: 0.66, pf: 1.11}
note    aggregate-only claim (n=1631) with no per-trade ledger: n/mean/t/pf
        cannot be re-derived, so none of them is published and the row is not ranked
```

It has no `code_path`, and zoo's independent reimplementation under four conventions
returned **n 1,625, mean −0.2008%, t −3.66, PF 0.68** against the published
+0.0492 / 0.66 / 1.11. No ledger was synthesized for it.

---

## 3. Verification

```
python3 tools/strategy_hub.py                      # 296 rows, 52 agents
python3 tools/hub_grounding_check.py               # INV-1 2, INV-3 0, STATUS_AT_RISK 0
python3 -m pytest tests/test_strategy_hub_strict_json.py \
  tests/test_strategy_hub_registry_coverage.py \
  tests/test_strategy_hub_all_trades.py \
  tests/test_hub_flaw_audit_invariants.py -q       # 23 passed
```

Board movement across both changes (296 rows, current `main` data):

| status | before | after |
|---|---|---|
| CANDIDATE | 74 | 62 |
| ACCUMULATING | 71 | 52 |
| OBSERVE | 22 | 46 |
| ELIMINATED | 83 | 90 |

`CANDIDATE` fell because the two grounded HEN-TAC/CH families now run their own
falsifiers on real ledgers rather than on submitted aggregates — several of those
falsifiers fire, which is the point of grounding them.

---

## 3b. The multiplicity hurdle was counted from the wrong denominator (fixed 2026-12-07)

**Broken:** `TRIAL_COUNT` is set by `reclassify_from_trades(rows)` and read by
`ladder()`. That function is called twice — once at ingest over every row, and once in
`apply_measured_ledgers()` over only the ~16 rows that gained a ledger at `n=0`.
The second call *assigned* the global, so the board-wide hypothesis count collapsed
from 225 to 16 and `trial_hurdle()` returned 3.00 instead of 3.29. Worse, the rows
attached during that second pass were graded against the shrunken hurdle, and the
TL;DR sentence — which reads the same global — published "3.00 … 0 row(s) moved"
while the ladder had actually moved 8.

Note the direction of the error: a *weaker* gate, and a page that understated its own
correction. Exactly the failure mode the gate exists to prevent.

**Fixed, two changes in `tools/strategy_hub.py`:**

1. `reclassify_from_trades()` now takes a **monotone max** of the count instead of
   assigning it, so a subset pass can never lower the board's hypothesis count.
2. `main()` runs **one final board-wide** `reclassify_from_trades(rows)` after every
   ledger merge and before `apply_evidence_hygiene()` / `apply_falsifiers()`, and
   prints `multiplicity: N hypothesis row(s), hurdle t>=X`. The last-laddered rows
   are now graded against the real denominator, and hygiene/falsifier demotions still
   run after it so they still win.

**Verified** (`python3 tools/strategy_hub.py`, exit 0). The numbers are recomputed on
every render from the rows present, so they differ by base — before the rebase onto
current `main` the board held 225 hypothesis rows (hurdle 3.29, 8 rows moved
PROVEN→FORWARD, 37 DSR demotions); on the rebased branch, which carries `main`'s newer
eliminations, it reads:

- console: `multiplicity: 237 hypothesis row(s), hurdle t>=3.31`
- page: `PROVEN requires t &ge; 3.31, the expected maximum of 237 independent null draws`
- page: `so 7 row(s) that used to compute as PROVEN now compute as FORWARD`
- page: `deflated Sharpe is now a GATE ... 39 row(s) carried DSR < 0.95 against 237 trials`
- statuses: ELIMINATED 100 / ACCUMULATING 57 / BLOCKED_ON_DATA 34 / OBSERVE 66 /
  CANDIDATE 27 / GATE 4 / RETIRED 8 (one CANDIDATE moved to OBSERVE when the true
  hurdle replaced the fixed 3.00 — a real tightening, not a regression)
- `python3 -m pytest tests/test_strategy_hub_strict_json.py
  tests/test_strategy_hub_registry_coverage.py tests/test_strategy_hub_all_trades.py
  tests/test_hub_flaw_audit_invariants.py -q` → 23 passed
- `python3 tools/check_panel_filename_resolution.py` → `OK: no tool builds a
  sanitised panel filename outside the allowlist.`

**Also fixed in this commit:** the `_hurdle_moved` counter crashed with
`TypeError: '>=' not supported between 'NoneType' and 'int'` when an evidence dict
held `n: null`. It now reads every numeric field through a `_num()` helper that
returns `None` for non-numbers, so a null field is skipped rather than compared.

---

## 4. Scope note — what is in this PR and what is not

**In:** `tools/strategy_hub.py`, the two `submissions/*.json` ledgers (the evidence
itself, which is an *input*), and this doc.

**Out:** `strategies_hub.json`, `strategies.html`, `strategies.json`,
`all_trades.json`, `all_trades.csv`, `trade_log.csv` — 1.35M lines of regenerated
artifacts. Same call the operator made for #1529/#1530: the artifacts are rebuilt by
the hub pipeline, and landing 1.35M generated lines around 73 lines of real change is
what made #1517 unmergeable. The published numbers move when the pipeline next runs.

---

## 5. Still open

1. **Persist eliminations across date loss.** `BOND_FOMC_RATE_DIRECTION_DRIFT` shows
   the gap; the render has no memory of a previous verdict.
2. **Recover the 30 rows / 7,318 trades with `stamp_kind=unknown`.** Until then those
   rows are capped at OBSERVE by §1, which is correct but not a measurement.
3. **Ground the six `HRV-*` rows** (`tools/harvest_results_repro.py`), `HEN-ETF_MOM_126_21_42`
   (`tools/etf_momentum_sweep.py`), `HEN-Z_FADE_200_09_VIX25` (`tools/hub_variation_lab.py`),
   `PC-01_rv5`/`PC-11_rsi50` (`scripts/pc01_pc11_measure.py`) and `FX-02-FULLHIST`
   (`tools/registry_measure.py`). They are demoted now, not grounded — reversible the
   moment a real ledger exists.
4. **The `--check` path still exits 2** on the unfalsifiable set; deliberately not
   armed in CI.
