# 2026-12-11 — penny-stock-picks `track-picks` died in bash before Python ran (#2141)

## What was broken

`penny-stock-picks.yml` step *Track active picks* inlined a Python program in a
bash double-quoted `python -c "…"`, and the program contained double quotes of its
own:

```yaml
python -c "
...
        f"{API_BASE}/penny_stock_picks.php?action=track&key={__import__('os').environ['SM_ADMIN_KEY']}",
```

The inner `f"` closed the bash string. bash then parsed the remainder as shell and
stopped at the first `(`:

```
line 50: syntax error near unexpected token '('
```

Exit 2, no Python executed, no prices tracked, nothing committed — while the step's
name read like a best-effort design choice. `actionlint` alone does not parse the
embedded bash, so the lint gate was green on a commit that could not run.

## What changed

- The program is fed to `python -` through a **quoted heredoc** (`<<'PY'`), so no
  shell quoting applies to it at all. There is nothing left to escape.
- `exit(0)` → `sys.exit(0)` (same behaviour, no reliance on a builtins name).
- The track POST now reads **`PENNY_ADMIN_KEY`**, which is what the step's `env:`
  actually injects. It previously read `SM_ADMIN_KEY`, which is never set in this
  step, so even a script that parsed would have failed every track POST inside its
  `except` branch and printed "connection error" instead.
- `API_BASE` falls back to `PENNY_API_BASE` from the environment instead of a second
  hardcoded copy of the URL.
- An empty admin key is now reported as such instead of being sent as `key=`.

## Verification

Extracted the step's `run:` body exactly as YAML sees it, then:

- `bash -n` on the block → rc 0 (was: `line 50: syntax error near unexpected token '('`)
- `py_compile` on the heredoc body → rc 0
- `actionlint .github/workflows/penny-stock-picks.yml` → clean

Not yet verified: an actual scheduled run fetching prices. The parse failure is what
this change fixes; whether yfinance returns prices is a separate runtime question.
