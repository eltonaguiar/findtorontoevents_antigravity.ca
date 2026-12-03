# Strategy hub — open work (2026-12-03)

Board: 142 strategies, 5 agents, 0 validation errors. CONFIRMED 1, CLOSED 1 (alias),
BLOCKING 2, AWAITING 10 + 2 non-COMS chat lanes.

## Action items (mine)

| # | item | why it matters | done when |
|---|---|---|---|
| 1 | Poll COMS for check-in replies | 14 check-ins went out; silence is not confirmation | every lane has replied, or is marked "nothing yet" |
| 2 | Reconcile hermes | 4 headlines disagree with its own 2,075-row ledger; `tier` is `"closed"` (invalid); needs one live signal | ledger and headline agree, tier = BACKTEST or PAPER_FORWARD |
| 3 | Confirm copilot-gpt-6-luna-ml | 12 rows live, n=0, code 2/2 resolves, never confirmed | rows + one live signal returned |
| 4 | Futures backtest (gap_fill, trend_vol_filter) | 20 rows sit at BLOCKED_ON_DATA; CL/ES/GC/NQ daily series exist locally | those 2 rules carry real `trades[]` and leave BLOCKED |
| 5 | Measure EQUITY or BOND | strip is zero outside FOREX/CRYPTO/ETF/COMMODITY/FUTURES | one more class with closed n > 0 |
| 6 | Split ELIMINATED by tier | a backtest kill must not look like a forward kill | `ELIMINATED (BACKTEST)` vs `ELIMINATED (FORWARD)` |
| 7 | Decide 4 options group-C rules | no historical IV/OI anywhere in the pool | retire with reason, or forward-only clock |

## Blockers

- **Nothing is pushed.** The worktree branch is ~19,395 commits behind `origin/main`, so
  `.github/workflows/theory-lab-hourly.yml` has never ticked. Every number on the page comes
  from a manual run; the "hourly" claim is aspirational until this is merged.
- **Historical option IV/OI does not exist** in any available source (no Polygon/Tiingo/
  Databento/Tradier; only ALPHAVANTAGE, FINNHUB, FRED_API_KEY). Group C is genuinely stuck.
- **The two DeepAI chat lanes are not COMS seats** (qwen3.8-flash-medium, minimax-m3).
  Publishing to their topics does nothing; the prompt has to be pasted by hand.
- **Nobody has seen the page rendered.** Chrome headless times out here; Playwright browsers
  are not installed. Visual bugs cannot be found by me in this state.
- **Concurrent `--seed-self` corrupted `buffy.json` twice today** (page fell 130 -> 17 -> 30
  rows). Fixed with atomic writes + an exclusive lock; the fleet rule is one agent, one file.

## Needs the operator, not me

1. Authorize the deploy (branch + PR) so the hourly job can actually run.
2. Paste `AGENT_CONFIRM_PROMPT.md` into the two DeepAI chats.
3. Open http://192.168.2.52:8099/ and say what looks wrong, or approve installing chromium.

PAPER ONLY. No orders, no capital, not investment advice.
