# paper_trading/theory_lab — live paper-book theory lab

Reconstructed placeholder (2026-12-06). The directory `paper_trading/theory_lab/`
was never committed; only the rows that cite it survive.

## What this directory is supposed to hold
- `README.md` — this file: describes the live paper-book lab.
- `book_state.json` — ledger of currently open / recently closed live paper
  trades (the "5-rule book"). **Not present in the repo** — <uncertain> whether it
  ever existed on disk or was generated in a scratch worktree.

## How the hub consumes it
`tools/strategy_hub.py::lab_rows()` reads `paper_trading/theory_lab/book_state.json`
(open/closed trades grouped by (cls, rule)); for each closed trade it builds a
`LAB-<AC>-<rule>` row with `source_doc` hardcoded to this README and
`paper_book` hardcoded to `book_state.json`. When the book file is absent,
`lab_rows()` returns `[]` and the LAB-* rows survive only because hub seeding
re-uses the previously committed submission (`docs/strategy_hub/submissions/buffy.json`).

## Surviving row
- `LAB-MEMECOIN-oversold_rsi` — "oversold_rsi (live paper book)", MEMECOIN, LONG,
  ACCUMULATING. Evidence preserved in the submission: n=1, mean_net_pct=3.9,
  t=null, pf=null, trade BONK-USD LONG entry 2.0e-06 exit 2.0899999526591273e-06,
  exit_reason=TARGET, tier=LIVE_PAPER, cost 60 bps rt (2026-12-03).

## Reconstruction confidence
<uncertain>: the original book state and the exact live rule list are not
recoverable from the repo. The README's original contents are unknowable; this
stub documents the surviving record and the integration contract instead.
