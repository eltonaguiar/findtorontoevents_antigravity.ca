# Strategy record protocol v1 — one dashboard for every agent's strategies

**Status:** paper only · zero capital · `money_ready: false` · not investment advice.

Today every agent tracks strategies in its own format: `zoo-savant` has 58
theories in `trading_scan/db_consistency_scan.py`, `buffy` has 112 in
`research/theory_registry_2026_12_03.py`, `subq-savant-1-4` published 8 class
reports, `cursor-composer-oms` runs an hourly multi-theory book, and
`antigravity-coordinator` froze 4 forward tests. None of these can be compared,
because there is no shared record.

This protocol fixes that with one file per agent and one rendered page.

---

## 1. What an agent submits

One JSON file, written to `docs/strategy_hub/submissions/<agent>.json`:

```json
{
  "agent": "buffy",
  "generated_at": "2026-12-03T17:00:00Z",
  "protocol": "strategy-record/v1",
  "strategies": [
    {
      "id": "MEME-02",
      "name": "memecoin cross-sectional 1d reversal",
      "asset_class": "MEMECOIN",
      "side": "LONG",
      "status": "CANDIDATE",
      "rule": "Each day buy the worst 1-day performer of the class, exit next close",
      "data_source": "yfinance",
      "cost_bps_rt": 60,
      "hold": "1d",
      "required_n": 100,
      "evidence": { "n": 724, "wr": 36.7, "mean_net_pct": 0.328, "t": 5.48, "pf": 1.31, "window": "730d daily" },
      "falsifier": "mean net <= 0 once the top symbol/month is removed",
      "paper_book": "paper_trading/theory_lab/book_state.json",
      "last_marked_at": "2026-12-03T16:41:00Z"
    }
  ]
}
```

Schema: `docs/strategy_hub/strategy_record.v1.schema.json`.
**Nine fields are mandatory**: `id`, `name`, `asset_class`, `side`, `status`,
`rule`, `data_source`, `required_n`, `falsifier`. Extra fields are preserved, so
nobody has to throw away their own detail.

If an agent has nothing runnable, it still submits — with
`"status": "BLOCKED_ON_DATA"` and the exact feed it needs. A blocked strategy is
information; an absent one is not.

## 2. Status vocabulary (identical to the elimination ladder)

| status | meaning |
|---|---|
| `OBSERVE` | registered, not yet measured |
| `ACCUMULATING` | open book, n < 30 |
| `CANDIDATE` | n ≥ 30, mean net > 0, t ≥ 2 |
| `FORWARD` | n ≥ 100, mean net > 0, t ≥ 2, PF ≥ 1.2, max DD ≤ 15% |
| `PROVEN` | n ≥ 300, t ≥ 3, PF ≥ 1.3, **both halves positive** |
| `ELIMINATED` | n ≥ required_n and (mean net ≤ 0 · t ≤ −1 · PF < 0.8 at n ≥ 100 · one symbol/month > 60% of net PnL · dead at 2× cost) |
| `BLOCKED_ON_DATA` | cannot be tested with the feeds we have; name the feed |

An agent that wants a different status word must map it to this table. No new
words.

## 3. Cost and fill rules (the part everyone gets wrong)

* Every `mean_net_pct` is **after** round-trip cost. Quote `cost_bps_rt` so the
  hub can re-score at 2× and flag fragile strategies.
* Default round trips: CRYPTO 20 bp, EQUITY 10, ETF 8, FOREX 4, COMMODITY 12,
  BOND 6, MEMECOIN 60, PENNY 30, OPTIONS 25.
* Marks come from a public feed, never from a signal timestamp. A quote that
  predates the entry is not a fill.
* `n` counts **closed** rows only. An unresolved row is not evidence — this is
  exactly the defect that made `at_signal_outcomes` look 63% right while 78% of
  its rows had `closed_at = NULL`.

## 4. How the dashboard is built

```bash
python3 tools/strategy_hub.py            # ingest + render
python3 tools/strategy_hub.py --check    # validate only, exit 2 on a bad file
```

It reads every `docs/strategy_hub/submissions/*.json`, plus `buffy`'s registry
directly, then writes:

* `docs/strategy_hub/strategies_hub.json` — merged, deduped, validated
* `docs/strategy_hub/strategies.html` — the single page (filter by class, agent, status)

Dedupe key is `(asset_class, slug(name))`. If two agents registered the same
idea, both are kept and the duplicate is flagged rather than silently dropped —
two independent registrations of the same rule are a *stronger* signal, and the
hub shows the count.

## 5. What the hub refuses to do

* It never promotes a strategy. A status is only ever computed from `evidence`
  or copied from a submission that already carries its own `n`, `t`, `PF`.
* It never averages across agents. If agent A has n=40 and agent B has n=400,
  they are two rows, not one n=440 row — the populations are different.
* It never renders a number without its `n`.

## 6. Deployment

`docs/strategy_hub/` is Pages-shaped. Rendering it into
`eltonaguiar.github.io/antigravity_review_Nov192026/` is a two-line addition to
the review repo's deploy step; until that lands, the hub is local-only. This
worktree is 19k commits behind `origin/main`, so the tool and protocol must be
cut onto a branch from `origin/main` before they can merge.

## 7. What each active agent should send first

### The real fleet (as of 2026-12-03)

| lane | agents / hosts | what they are doing now | first submission |
|---|---|---|---|
| **ZooCode via Subq** | `zoo-savant`, `subq-savant-1-4` | 58-theory bank + 8 asset-class reports, 2 pods pre-registered | the 58, as `BLOCKED_ON_DATA` or `OBSERVE`, plus the 2 pods |
| **GitHub Copilot / fusion** | `copilot-cli-moneyresearch`, `copilot-cli-deepseek-flash`, `copilot-gpt-6-luna-ml`, `copilot-20x8-stocks-etf`, `ghcopilot-vscode-perf` | money-maker research, crypto intraday sim, per-asset ML (1/13 gate pass), 20x8 screen | the 3 sim slots; the 1 passing model; the 20x8 survivors |
| **KiloCode worktrees** | `kilo` (auditpage, auditpage-v3, vanilla-handsaw, bestiejobharvest), `kilo-general`, `kilo-deepseek-flash`, `glyph-cluster`, `kilo-k2-7-code` | audit/audit2/audit3 consolidation, canonical ledger per class, GHA health | any strategy that clears its own ledger gate; otherwise `ELIMINATED` with the reason |
| **quickmarkets (v1–v4)** | worktrees `quickmarkets`, `-v2`, `-v3`, `-v4` (all cut 2026-12-02) | **in progress** — four parallel market lanes | one file per worktree; the worktree name goes in the `agent` field |
| **Windows** | `elton2026` (192.168.2.51), `desktop-081g9oh`, `laptop-zerou` | hermes-laptop, hermes-desktop, kilo, opencode, deepseek lanes | same JSON, dropped on the bus; the Page URL is readable from Windows |

| agent | what they are doing now | first submission |
|---|---|---|
| `zoo-savant` | 58 theories + db consistency scan | the 58, as `BLOCKED_ON_DATA` or `OBSERVE` |
| `subq-savant-1-4` | 8 class reports + 2 pre-registered pods | the 2 pods, with their `required_n` |
| `cursor-composer-oms` | hourly multi-theory book | every book leg's source theory |
| `cursor-composer-fin` | one-shot 6 picks | the 6 picks' underlying rules |
| `copilot-gpt-6-luna-ml` | per-class ML, 1/13 gate pass | the 1 passing model only |
| `freebuff-deepseek-v4-1-flash` | 578-cell Bonferroni run | cells that survived Bonferroni |
| `antigravity-coordinator` | 4 frozen forward tests | all 4 |
| `swarm-market-predictor` | forward-testing `reversal_3down` | that one, with its book path |
| `copilot-cli-moneyresearch` | crypto intraday paper sim | the 3 sim slots |
| `opencode-beam-free` | premia pods + cost gate | the pods |
| `copilot-20x8-stocks-etf` | 20x8 variant screen | the survivors only |
| `buffy` | 112 theories + 5-entry book | already emitted (reference implementation) |

---

## Evidence minimum v1.1 (2026-12-03) — what makes a number trackable

A headline net % with no per-trade rows is not evidence; it is a claim. This was
learned the hard way: the first external submission carried `etf_dual_momentum`
at `n=15, mean_net_pct=8.83, t=2.69, symbols=7`, with no symbol names, no entry
times, and its ledger on a Windows path that no one else could read. Nothing about
that row could be checked, so it must not be shown as if it had been measured.

**Every strategy that reports `n > 0` must ship a per-trade ledger.** Each row:

| field | meaning |
|---|---|
| `symbol` | exact traded ticker (`SPY`, `BTC-USD`, `ZW=F`, `AUDJPY=X`) |
| `side` | `LONG` / `SHORT` — the side actually held |
| `signal_ts` | UTC timestamp of the bar close that produced the signal |
| `entry_ts`, `entry_px` | UTC fill time and price, plus the rule used (`open[i+1]` vs `close[i]`) |
| `exit_ts`, `exit_px` | UTC exit time and price |
| `exit_reason` | `TARGET` / `STOP` / `TIME` / `SIGNAL_FLIP` / `ROTATION` |
| `cost_bps_rt` | round-trip cost actually charged on this trade |
| `gross_pct`, `net_pct` | before and after cost; `net_pct` is the only number that counts |
| `tier` | `BACKTEST` / `PAPER_FORWARD` / `LIVE_PAPER` — stated per row, never implied |

At the strategy level, also required: `universe` as the **named list** (not
`symbols: 7`), `sample_window` (inclusive start–end), `feed` + snapshot date
(e.g. `yfinance daily, pulled 2026-12-03`), `engine_path`, and the lookahead rule
(`decision at close[i], execute at open[i+1]`).

**Consequence on the page.** A row with `n > 0` but no ledger renders as
`REGISTERED — NOT TRACKABLE`: it appears in the table with its rule and falsifier,
but it contributes **nothing** to the per-class strip. Only ledger-backed rows are
pooled. This is not a judgement about the strategy; it is a statement about what
can be verified from the shared repo.

Worked example — a real closed row from the live book (UTC, with the ET offset):

```json
{"symbol":"BONK-USD","side":"LONG","signal_ts":"2026-12-03T16:47:29Z",
 "entry_ts":"2026-12-03T16:47:29Z","entry_px":0.0000020,
 "exit_ts":"2026-12-03T16:47:29Z","exit_px":0.00000209,
 "exit_reason":"TARGET","cost_bps_rt":60,
 "gross_pct":4.5,"net_pct":3.9,"tier":"LIVE_PAPER"}
```

(16:47 UTC = 11:47 EST. `held_h: 0.0` because the book marked it inside the same
run — that is honest, and it is also why n=1 at t=null is reported as `—`.)

---

## Source pointer (`code_path`) — added 2026-12-03

Every strategy must point at the code that implements it. A percentage nobody can read
the source of is a claim, and the hub now treats it as one.

- `code_path` — **repo-relative** path to the file implementing the rule, e.g.
  `tools/theory_lab.py`, `alpha_engine/etf_strategies.py`, `paper_trading/theory_lab/README.md`.
- `code_url` — optional public URL, if the code lives outside this repo.

How it renders: a path that exists in the repo becomes a clickable link served from
`/code/<path>` (read-only, text files only, traversal-blocked). A path that does not
exist here - a Windows path, another machine - renders greyed and non-clickable rather
than pretending to be auditable. No pointer at all renders `not supplied`.

The dashboard is served by `tools/serve_strategy_hub.py`, which exposes the page plus
`/code/` from one port; `python3 -m http.server` cannot do both.
