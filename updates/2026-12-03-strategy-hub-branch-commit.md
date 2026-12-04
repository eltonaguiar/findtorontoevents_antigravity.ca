# Strategy hub: committed on its own branch (2026-12-03)

## What was wrong

The whole multi-agent strategy hub existed only as untracked files in one worktree. It was reachable at
`http://192.168.2.52:8099/` while the server ran, and would have disappeared with the worktree. Nobody else
could audit it, and nothing on the page could be traced back to a commit.

The worktree itself is on `fix/resolver-terminal-tags-persist` at `c1263b4bba98`, which is **19,502 commits
behind `origin/main`**, and it carries ~1,789 uncommitted changes belonging to other agents (mostly
`.github/workflows/*.yml` and older `updates/*` files). Committing everything, or committing onto that branch,
would have mixed other agents' work into the hub's history.

## What was done

Created a branch containing **only** hub-owned paths:

```
branch: feature/strategy-hub-registry-20261203   (from c1263b4bba98)
git add docs/strategy_hub \
        tools/strategy_hub.py tools/theory_lab.py tools/serve_strategy_hub.py tools/futures_rule_backtest.py \
        research/theory_lab notes/2026-12-03 \
        updates/2026-12-03-strategy-hub-*.md
```

Deliberately **not** staged: every other modified/untracked path in the worktree — in particular
`updates/index.html`, the `M updates/*` docs, and every `.github/workflows/*.yml` change. Those belong to
other agents and to unrelated workstreams.

Nothing was pushed. Commit is local only, per AGENTS.md ("only push your own changes", and this branch's base
is far behind main).

## Included

| path | what it is |
|---|---|
| `tools/strategy_hub.py` | registry: ingest/validate/render, evidence minimum v1.1, status ladder, `--check`, `--seed-self`, atomic write + seed lock |
| `tools/theory_lab.py` | paper book / mark / score; idempotent per-hour books, history-by-id closes |
| `tools/serve_strategy_hub.py` | local server: page at `/`, read-only source at `/code/<path>`, extension whitelist |
| `tools/futures_rule_backtest.py` | futures replay (CL/ES/GC/NQ, 6 bps) that produced the futures ledger |
| `docs/strategy_hub/**` | `PROTOCOL.md`, `FEEDBACK_ROSTER.md`, `TODO.md`, `AGENT_CONFIRM_PROMPT.md`, `submissions/*.json`, generated `strategies.html` |
| `research/theory_lab/**` | futures ledger + parking lot for parked ideas |
| `notes/2026-12-03/**` | COMS messages sent and the reconciliation evidence |
| `updates/2026-12-03-strategy-hub-*.md` | the fix documentation for this workstream |

## Verification

- `python3 tools/strategy_hub.py --check` -> **143 strategies, 5 agents, 0 errors**
- `docs/strategy_hub/submissions/buffy.json` -> **113 rows** (the generated registry; agents must not write it)
- `git show --stat HEAD` reviewed: every changed path is hub-owned, no `.github/` file, no other agent's submission
- `git status --porcelain` afterwards: the 1,789 unrelated changes are still uncommitted, untouched
- Page serve smoke test was already done earlier in the session (200 on `/` and on `/code/<path>`, traversal refused)

## Second commit: EQUITY and BOND measured (same branch)

The per-class strip had no EQUITY or BOND evidence at all — five classes pooled trades and three rendered
empty. The cached daily bars were already in the repo (`data/research_cache/SPY.csv`, `TLT.csv`, 3,744 bars
each), so this did not need new data or credentials.

New `tools/equity_bond_measure.py` measures one pre-registered rule per class:

| class | symbol | rule | closed | mean net | t | PF | status |
|---|---|---|---|---|---|---|---|
| EQUITY | SPY | long above daily SMA200, exit below | 34 | **+4.6627%** | 1.95 | 4.63 | ACCUMULATING |
| BOND | TLT | long above daily SMA200, exit below | 83 | **−0.171%** | −0.30 | 0.85 | ACCUMULATING |

Conventions match `PROTOCOL.md`: decision at `close[i]`, execution at `open[i+1]`, cost charged per class
from the hub's own `COST` table (EQUITY 10 bps, BOND 6 bps round trip), `tier: BACKTEST`, open legs are not
written as trades. Neither row is a claim of edge: EQUITY is n<100, BOND's mean is negative and nowhere near
significance, so both stay ACCUMULATING. The BOND measurement is the useful negative result — TLT trend
following does not pay after cost on this sample.

`seed_self()` now merges `research/theory_lab/equity_bond_ledger.json` the same way it merges the futures
ledger, so the rows survive regeneration instead of being overwritten.

## Known limitation

The branch's base is 19,502 commits behind `origin/main`, so this commit is not mergeable as-is. It is a
recoverable record, not a deployable change; rebasing onto current main is a separate, human-approved step.

## Third commit: live-bar refresh, page TL;DR, sorting and drill-down

The page showed numbers built on cached bars that ended **2026-11-20** (SPY/TLT),
**2026-11-29** (futures). `yfinance` was verified to return bars through
**2026-12-03** on this host, so the staleness was fixable rather than a hard limit.

* `data/cache/live_daily/{SPY,TLT}.csv` refreshed (2,513 bars each, 2016-12-05 →
  2026-12-03); `tools/equity_bond_measure.py` prefers that directory and labels
  the row `data/cache/live_daily (yfinance refresh)`.
* Re-measured on the live panel: EQUITY `eq_spy_200d_trend` n=30, **+2.6902%**,
  t=1.48 (was +4.6627%, n=34 on the older cache); BOND `bond_tlt_200d_trend`
  n=48, **−0.3472%**, t=−0.46 (was −0.171%). The equity edge shrank on the
  fresher, shorter window and neither is significant — reported as such.
* Page: TL;DR picks the top row by status → t → mean and shows its class, agent,
  closed count, mean, t, PF (derived when missing), window, ledger symbols and
  open-vs-closed pick state; a data-freshness line states the newest bar behind
  the numbers; seven sortable columns; click a row for rule, falsifier, hold,
  costs, required_n, universe, symbols, code path, open pick and the last three
  closed trades.

Verification: `--check` → 144 strategies / 5 agents / 0 errors; page contains the
TL;DR, freshness line, 7 sortable headers and per-row `data-detail`.
