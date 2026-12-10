# forward_test circuit breakers never ran: two shell-quoting defects in one Python block

**Date:** 2026-12-10 — fixes #2007.

The circuit-breaker step embeds Python in `python -c "…"`. Inside a **double-quoted** shell string, both `"` and backticks are live:

| line | text | effect |
|---|---|---|
| 91 | `` # envelope read win_rate off the `results` dict `` | backticks are **command substitution** — bash executed `results` |
| 92 | `# reported "results: WR 0.0%" …` | the `"` **ends the shell string**, truncating the Python program |

Reproduced by extracting the step's `run:` block and executing it:

```
$ bash cb.sh
line 1: results: command not found          <- backtick substitution
No survivor backtest results found skipping circuit breakers   <- truncated program's first exit path
```

So the breakers were skipped, and the step still exited 0 — a silent no-op behind a green run.

## Fix

Both comment lines now use single quotes only, with a short note recording the hazard:

```python
# envelope read win_rate off the 'results' dict itself and always
# reported 'results: WR 0.0%' (fixed 2026-12-10).
# NOTE: this python source sits inside a double-quoted shell string, so any
# double quote in these comments ends the string and truncates the program.
# Use single quotes only (this is what broke the breakers - issue #2007).
```

## Verification — three fixtures, executed as the shell sees them

| fixture | rc | stderr | stdout |
|---|---|---|---|
| strategy breaching all three limits (`WR 10%`, `PF 0.5`, `DD 30%`) | 0 | clean | `CIRCUIT BREAKERS TRIGGERED:` + all three lines + warning |
| healthy strategy (`WR 60%`, `PF 1.5`, `DD 5%`) | 0 | clean | `All circuit breakers passed` |
| no results file | 0 | clean | `No survivor backtest results found skipping circuit breakers` |

Before the fix the middle case could not be reached at all: the program stopped at the truncated first branch.

## Caveat on scope

These breakers are informational by design (`::warning::`, exit 0), so this fix makes them *run*, not fail the build. Making them fatal is a
separate decision.
