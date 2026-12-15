# 2026-12-15 — picks-now class gate, tag-board reconciliation, one class vocabulary, and the first challenger round for BOND, MEMECOIN and PENNY_STOCK

## What was wrong

Four separate defects, all found while trying to answer "which asset class could carry real money".

1. **The picks-now gate accepted a small sample as a pass.** `tools/picks_now_intrabar_gate.py` blocked a class
   only when `n >= 100 and verdict == "FAIL"`, and only for three hard-coded classes. ETF (n=75, WR 6.7%,
   PF 0.080) and BOND (n=43, WR 7.0%, PF 0.293) sat under the threshold, so they supplied **19 of the 23 live
   STRONG_BUY labels**. The gate could not fire exactly where the measurement was worst.
2. **`top_edges_per_class.json` disagreed with itself.** `top_edges_proven` held at most 10 rows while
   `n_bonferroni_pass` counted 90 of 200 EQUITY cells. The two fields answer different questions, and the list
   was capped, so its length was never a count.
3. **The class vocabulary was split.** Writers and the intrabar file use `MEMECOIN`; the published board read
   `MEME` with 10 legacy rows. A measured class looked unmeasured because of its spelling.
4. **Three classes had never been challenged.** BOND, MEME and PENNY_STOCK carried no challenger row on
   /audit4 §03, so "0 of 7 tested" was the honest coverage statement.

## What changed

### 1. Gate (`tools/picks_now_intrabar_gate.py`, `tools/picks_now_professional.py`)
- `apply_class_fail_gate` now calls a new `class_fail_reason(asset_class, class_truth)`.
- A class may not supply `STRONG_BUY`/`BUY` when its own intrabar truth fails in either of two ways:
  **verdict FAIL**, or **n >= 20 with WR < 40% or PF < 1.0** (`MIN_CLASS_N_GATE`, `CLASS_WR_FLOOR`,
  `CLASS_PF_FLOOR`). Sample size is no longer an escape; a class below 20 rows is left alone rather than judged.
- The hard-coded three-class set was removed, so the rule applies to every class that has truth.
- The probation-sleeve exemption is unchanged.
- `gate_status` becomes `CLASS_DEMOTED` whenever the class gate changes the label.
- The published `pro_level_gate` string now states the real rule.
- New `replay_class_gate()` and a CLI (`python tools/picks_now_intrabar_gate.py replay [picks.json]`). It is
  **read-only**: it compares the saved labels with what the current gate would produce and does not rewrite the
  deployed payload.

### 2. Tag board (`tools/audit_pick_funnel/top_edges.py`)
- New per-class counts: `n_proven` (all cells passing every gate), `n_proven_listed` (the 10-row display view),
  `n_bonferroni_only` (passes the win-rate test and nothing else), and `n_bonferroni_pass_and_holdout_pass`.
- The payload carries a `count_fields` note that says which field is a count and which is a cap, and that the 670
  cells are nested cuts of ~3,000 closed picks.
- The markdown summary prints `n_proven` next to the listed rows.

### 3. Vocabulary (`tools/asset_class_canon.py`, new)
- One alias map: `MEME -> MEMECOIN`, `PENNY`/`PENNYSTOCK`/`CHEAP_STOCK -> PENNY_STOCK`, `STOCKS -> EQUITY`,
  and the rest. Applied at read time in `top_edges.py`; no producer's file is rewritten.

### 4. First challenger round (`tools/audit4_challenger_round2.py`, new)
- Same method as /audit4 §03: MA 50/200, Keltner 20, Donchian 20; daily adjusted bars from 2016-01-01; signal on
  the close, fill at the next bar's **open**; 60/40 chronological split by entry date (section 03's convention,
  declared in the run header so it does not become a fourth one); per-class cost **plus** a uniform 5 bps reading.
- Pass line declared before the run: OOS PF > 1.2, OOS n >= 100, bootstrap 95% CI on the OOS mean excludes zero.
- PENNY_STOCK is filtered to names whose last close is under $5, and the filter records what it drops.

## Results

| class | incumbent PF | best challenger (OOS) | verdict |
|---|---|---|---|
| BOND | 0.293 | KELT 1.022, n=146, CI [−0.451, +0.587] | FAILS THE BAR — sample is large enough, the edge is not there |
| MEMECOIN | 0.622 | KELT 1.545, n=52, CI [−5.041, +14.437] | UNDER-POWERED (≈775 OOS trades needed) |
| PENNY_STOCK | 0.178 (4 rows) | DONCH20 0.795, n=84, CI [−7.192, +4.256] | UNDER-POWERED, every cell negative, even at 5 bps |

Coverage on /audit4 is now **10 of 10 classes tested**, and the headline did not change: 0 survived.

Gate replay on the saved 18:38Z board (28 picks, read-only):

| reading | STRONG_BUY | WATCH | changed |
|---|---|---|---|
| published | 23 | 5 | — |
| same picks, fixed gate | **0** | **28** | 23 (ETF 13, BOND 6, FOREX 4) |

Tag board, regenerated 2026-12-15 01:00Z (670 cells): EQUITY bonf 89 / n_proven 88, CRYPTO 9 / 8, FOREX 9 / 0,
COMMODITY 0 / 0, MEMECOIN 0 / 0. Every class satisfies `n_bonferroni_pass >= n_proven`; the assertion was run.

## Also added
- `docs/gameplan_per_asset_class_2026-12-15.md` — per-class plan to reach one real-money class. Its answer:
  no class is investable for alpha today; the indexed beta sleeve plus a T-bill sleeve is what real money buys,
  and the first alpha candidate is the ETF `M_L252_k8` slot with promote/kill rules written before the window.

## How it was verified
- `python -m unittest tests.test_picks_now_class_gate tests.test_pro_level_intrabar_gate` → **26 tests, OK**
  (new file covers ETF/BOND below n=100, FUTURES failing on verdict at WR 42.7%, a tiny sample left alone,
  the probation exemption, and the alias map).
  Note: `pytest` cannot run in this environment because of a pre-existing `--browser` argument conflict between
  conftest plugins; `unittest` is the working runner.
- `python tools/picks_now_intrabar_gate.py replay` → before 23/5, after 0/28, 23 changed labels with a reason each.
- `python tools/audit_pick_funnel/top_edges.py` → regenerated JSON, counts reconciled, markdown written.
  The MySQL `tournament_rating_algorithms` insert still fails on a duplicate key — pre-existing, best-effort.
- `python tools/audit4_challenger_round2.py` → all three classes evaluated; JSON written with its convention header.
- Page guards: markers `The Challenger Ledger` and `0 proven` present, 19 tables, `div` 66/66 balanced,
  no raw `inf`/`NaN`.
- Live check after deploy: see the deploy run of `audit4-page.yml`.

## Not done
- The published `picks_now.json` is **not** rewritten. The next scheduled picks-now run applies the fixed gate;
  the page quotes the replay so the before/after is visible in the meantime.
- No class was promoted. Nothing is sized. The ETF candidate was not promoted early.
