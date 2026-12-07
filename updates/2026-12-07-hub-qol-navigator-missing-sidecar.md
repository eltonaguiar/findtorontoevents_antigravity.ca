# Hub: the QoL navigator sidecar was referenced but never committed

**Date:** 2026-12-07
**Source:** `d02-strategies-crossref-20261205` working tree (uncommitted), salvaged onto `main`
**Files added:** `tools/strategy_hub_qol_navigator.js`, `tests/test_hub_qol_navigator_sidecar.py`, `tests/hub-qol-navigator.spec.ts`, `tests/fixtures/**`

## What was wrong

`main`'s `tools/strategy_hub.py` renders the hub page with:

```python
def _load_qol_navigator_js():
    return _load_qol_js("strategy_hub_qol_navigator.js")
...
.replace("__NAV_JS__", _load_qol_navigator_js())
```

But `tools/strategy_hub_qol_navigator.js` **is not on main** — only its sibling
`strategy_hub_qol_searchcsv.js` is. `_load_qol_js` is deliberately forgiving:

```python
"""A missing file yields an empty string: the token simply disappears and the
page still works."""
```

So the page renders, `__NAV_JS__` collapses to nothing, and the navigator UI
just isn't there. No error, no 404, no failing build — a silently degraded page
that looks intentional. Nothing in CI could catch it, because the absence of a
file is not an assertion failure anywhere on main.

Verified on `origin/main`:

```
git show origin/main:tools/strategy_hub.py | grep _load_qol_navigator_js   # present
git ls-tree -r --name-only origin/main | grep -i qol                      # only searchcsv.js
```

## What changed

- `tools/strategy_hub_qol_navigator.js` — the 796-line sidecar the template
  expects (kept as a sidecar rather than inlined so regex-heavy JS never has to
  survive Python string escaping, per `_load_qol_js`'s docstring).
- `tests/test_hub_qol_navigator_sidecar.py` — 35 tests pinning the contract:
  `node --check` parse, byte budget, no `__…__` template token leakage, no
  external origins, same-origin relative fetches only, the hub hook names it
  depends on, Python/JS `safe_name` agreement, and fixture↔sidecar sync.
- `tests/fixtures/**` — the committed fixture (`hub_qol_fixture.html`, 4 CSV
  ledgers, `manifest.json`, `make_hub_qol_fixture.py`) the sync tests read.
- `tests/hub-qol-navigator.spec.ts` + a matching `testIgnore` entry in
  `playwright.config.ts` so the spec is registered consistently.

## Verification

```
python3 -m pytest tests/test_hub_qol_navigator_sidecar.py -q
# 35 passed
```

Before adding `tests/fixtures/`, three fixture-sync tests failed
(`tests/fixtures/ledgers/ missing`) — which confirms those tests genuinely
couple the fixture to the sidecar rather than passing vacuously.

## Not verified

`tests/hub-qol-navigator.spec.ts` is a Playwright spec and was **not** run
here (it needs the local server on :5173 and a browser). It is registered in
`playwright.config.ts`'s ignore list, matching how the other hub specs are
handled. The navigator's runtime behaviour in a real page is therefore
unconfirmed by this session; only the Python-side contract is tested.
