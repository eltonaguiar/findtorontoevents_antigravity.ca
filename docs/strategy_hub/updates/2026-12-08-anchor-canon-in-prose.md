# Anchor canon in prose: 27 markdown lines said PC-09 11.9, zero said 10.7

> **Superseded:** Anchor values recorded before 2026-12-08 reflect the SPY-fallback era. `tools/ci_anchor_gate.py` is the only authority.

## What was broken

`tools/ci_anchor_gate.py` moved twice in two days and only the code moved with it:

| date | anchor | before (SPY fallback) | after |
|---|---|---|---|
| 2026-12-06 | BOND_TLT_TREND | 8.7 LAGS | **-0.1 BEATS** (TLT panel restored) |
| 2026-12-08 | PC-09 | 11.9 LAGS | **10.7 BEATS** (PENNY now benchmarks IWC) |

Every markdown file on `origin/main` still said `PC-09 11.9` (27 occurrences) and
none said `10.7`. The actively misleading one was `progress_strategy_review.md:16`,
which presented *"anchors canonical (N07 8.6 LAGS / PC-09 11.9 / BOND_TLT_TREND 8.7
/ ETF-SWEEP-1 9.0 BEATS)"* as **current state** — two of those four were retired
values, labelled canonical.

The 25 entries in `docs/strategy_hub/updates/2026-12-06-…md` were true when written
(they mix eras: the TLT-era BOND -0.1 sits beside the pre-IWC PC-09 11.9). That is an
**unmarked supersession**, not an error, so they were kept verbatim and labelled.

Concrete harm: a reader or agent that takes 11.9 as canon either reports the correct
hub as wrong, or "repairs" the anchor back to 11.9 — and then the gate fails against a
correct hub. The defect flips from silent to red for the wrong reason.

## What changed

1. `progress_strategy_review.md` now opens with a **Current canon** block (authority
   `tools/ci_anchor_gate.py`, `AUTHORITY_CHANGED` 2026-12-08, PC-09 10.7 BEATS /
   BOND_TLT_TREND -0.1 BEATS) and the Cycle-14 line says its anchors were *then*
   computed under the SPY fallback and are superseded — it names the authority file.
2. One superseded notice at the top of **every** `docs/strategy_hub/updates/*.md`.
   The historical entries are untouched: they remain a true log of what each regen saw.
3. **`tools/anchor_prose_check.py`** (new): greps markdown for anchor assertions
   (`PC-09 <n>` / `BOND_TLT_TREND <n>` / `N07 <n>` / `ETF-SWEEP-1 <n>` on a line that
   talks about the benchmark) and fails when the number is not `CANONICAL`. Files under
   `docs/strategy_hub/updates/` are exempt from the value rule **only** while they carry
   the notice. Trade-count table cells (`| PENNY | PC-09 | 154 / 11.27 |`) are not
   assertions and are ignored.
4. `tools/ci_anchor_gate.py` gained `AUTHORITY_CHANGED = "2026-12-08"`, a banner printed
   on every run, and `--print-canon` (JSON: authority, authority_changed, anchors). A
   prompt quoting another value is now visibly stale instead of plausibly current.
5. The cron prompt that still asserted `PC-09 11.9 LAGS` / `BOND_TLT_TREND 8.7 LAGS` was
   rewritten to read the gate (`--print-canon`, then the gate as the check) instead of
   re-deriving anchors with `benchmark_vs_spy`, and repointed from the stale `fte_repo`
   checkout to the clone whose `origin/main` carries the gate.

## Verification

```
$ python tools/ci_anchor_gate.py
Canon authority: tools/ci_anchor_gate.py  |  AUTHORITY_CHANGED = 2026-12-08  |  HERMES-N07 8.6 LAGS, PC-09 10.7 BEATS, BOND_TLT_TREND -0.1 BEATS, ETF-SWEEP-1 9.0 BEATS
PC-09 | OK | 10.7 | BEATS_BENCHMARK ... (rc 0)

$ python tools/anchor_prose_check.py
prose-vs-canon check: 8962 markdown file(s) ... OK (rc 0)

$ python -m pytest tests/test_anchor_canon_prose.py -q
8 passed
```

`tests/test_anchor_canon_prose.py` proves the check bites: it reverts
`progress_strategy_review.md` to the retired line in a scratch copy and requires
violations naming `PC-09 11.9` and `BOND_TLT_TREND 8.7`; it also requires the gate to
reject a hub that still carries `11.9` (no "accept both" compatibility mode), and that
every historical log carries the notice.

`grep -rn "PC-09 11.9" --include='*.md'` now matches only
`docs/strategy_hub/updates/2026-12-06-…md` and `2026-12-07-…md` — both carrying the
superseded notice — and zero current-state files.
