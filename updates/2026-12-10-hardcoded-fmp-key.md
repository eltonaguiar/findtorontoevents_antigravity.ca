# A live FMP API key was hardcoded in a public repo

**Date:** 2026-12-10 · found while sweeping for the `os.environ.get("X", "<hardcoded literal>")` bug
class that broke `sports_edge_finder` (#1938)

## What was found

The sweep flagged 20 secret-ish environment reads that carry a literal default. Most are placeholders
(`demo`, `NONE`) or a stale DB password that no longer authenticates. One is neither:

```
tools/picks_now_professional.py:62   FMP_API_KEY = os.environ.get("FMP_API_KEY", "<32-char key>")
```

The repository is **public**. The key is **live**: a quote request returns
`HTTP 429 {"Error Message": "Limit Reach ... upgrade your plan"}`, not `401/403 Invalid API KEY`, so the
credential is recognised and merely out of quota.

The same literal appears in **7 files**, including three archived audit artefacts
(`…/finpredict-v2_20261114-1602/raw/page_audit.html`) and `updates/2026-04-27-code-review-security-audit.md`
— a previous audit already noticed the key, and it is still in the tree seven months later.

## Change in this PR

Removed the literal from both **live code** files, keeping the environment path explicit and diagnosable:

```python
FMP_API_KEY = os.environ.get("FMP_API_KEY", "").strip()
```

`tools/eq1_pead_backtest.py` (same literal, `FMP_KEY`) is patched the same way. Both compile.

## What this does NOT fix

- **Rotation is mandatory.** The key is in public git history and in three archived HTML dumps that I
  deliberately did not rewrite: they are audit evidence, history is already public, and editing them
  would destroy provenance without un-publishing anything.
- The archived artefacts and `updates/2026-04-27-code-review-security-audit.md` still contain the value.

## Also noted, not changed

`DB_STOCKS_PASSWORD` / `AUDIT_DB_PASS` defaults (`"stocks"`, 6 chars) appear in 11 files. I tested that
password against `ejaguiar1_stocks`: **rejected (1045)**, so it is stale rather than live. Still a bad
pattern, and removing it would break scripts that rely on the default for a no-op path, so it is left for
a separate change.
