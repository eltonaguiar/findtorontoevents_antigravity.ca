# Drop the unused python-jose pin

## What was wrong

`python-jose==3.3.0` is pinned at line 45 of these two files:

- `trading_system/requirements.txt`
- `KIMI_CLAW_RESEARCH_FEB162026/trading_system/requirements.txt`

Version 3.3.0 has no fixed release. Dependabot reports 2 alerts on it
(CVE-2024-33663, CVE-2024-33664) and there is nothing to upgrade to.

No code uses it. `grep -rln "jose" --include=*.py` over the repo finds only
false positives in `tradingview-mcp/.venv/.../sympy` (the substring "jose" in
`juxtapose`-like names). There is no `from jose import`, no `import jose`, and
no `importlib` / `__import__` reference to it.

## What changed

Removed the pin from both files. Nothing else changed.

## How it was checked

- `grep -rn "python-jose" --include=*.txt --include=*.toml --include=*.cfg .`
  (excluding worktrees) shows only these two lines, so no other manifest
  declares it.
- `grep -rn "jose" --include=*.py` shows no real import.
- Both edited files were syntax-checked by reading them back after the edit.

## Risk

If any code imports `jose` lazily inside a function, that path would raise
`ImportError` at call time, not at startup. The grep says no such call exists.

## Follow-up

After merge, the next Dependabot scan should close the 2 python-jose alerts.
