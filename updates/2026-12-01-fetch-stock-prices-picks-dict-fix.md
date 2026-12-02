# `fetch_stock_prices.py` read `picks` as a list — collected zero pick symbols

**Date:** 2026-12-01
**Branch:** `fix/fetch-stock-prices-picks-dict`
**File:** `audit_trail/fetch_stock_prices.py`
**Scope:** picks-read path only. No routing change. No pricing change.

## What was broken

`audit_trail/fetch_stock_prices.py` built its symbol list like this:

```python
for section in ['active_picks', 'closed_picks', 'picks']:
    items = payload.get(section, [])
    if not isinstance(items, list):
        continue
```

In the live `audit_trail/data/dashboard_payload.json` (37,332,332 bytes),
`picks` is a **dict**, and the two legacy top-level keys do not exist at all:

```
picks.active         list  len=10
picks.active_raw     list  len=4325
picks.recent_closed  list  len=3500
picks.ueps_kpi       dict  len=7
picks.smart_picks    list  len=0
'active_picks' in payload -> False
'closed_picks' in payload -> False
```

So `payload.get('active_picks', [])` → `[]` (miss), `payload.get('closed_picks', [])`
→ `[]` (miss), `payload.get('picks', [])` → a **dict** → `isinstance(dict, list)`
is `False` → `continue`. **Every** branch skipped. Zero pick symbols were ever
collected; the fetcher priced only its 61 hardcoded tickers.

Worse, `.github/workflows/audit-dashboard.yml:187` runs it as:

```
timeout 60 python audit_trail/fetch_stock_prices.py || echo "Stock price fetch skipped (timeout/error)"
```

so nothing surfaced the total absence of pick-driven price refresh.

## What changed

1. **Read the dict explicitly.** New `PICKS_SECTIONS = ('active', 'active_raw',
   'recent_closed')`, iterated against `payload['picks']` as a dict.
2. **Extracted a pure, testable reader** — `collect_pick_symbols(payload, warn=...)`
   returning `(symbols, report)` where `report[section] = {'rows': n, 'added': n}`.
3. **Warn loudly when zero.** `main()` now prints a per-section breakdown,
   a total, and emits to stderr:
   `WARN: ZERO stock symbols collected from N pick rows ... The picks reader is broken`.
   Also warns when the payload is missing, `picks` is absent, `picks` is not a
   dict (schema flip), or an individual section is not a list.
4. **`main(payload_path=None, output_path=None)`** — optional params so the
   behaviour is testable hermetically. Defaults are exactly the previous paths,
   so runtime behaviour is unchanged.
5. **Membership rule deliberately untouched.** `_is_stock_symbol()` is a verbatim
   extraction of the original predicate, including
   `len(sym) <= 5 and sym.isalpha()`. Routing is not this PR's business.

## Measured result (real payload, `dashboard_payload.json`)

| | before | after |
|---|---|---|
| pick rows scanned | 0 (all sections skipped) | **7,835** |
| unique symbols from picks | **0** | **157** |
| total symbols priced (picks ∪ 61 hardcoded) | **61** | **178** |

Per-section: `active` 10 rows → 8 symbols; `active_raw` 4,325 rows → 99;
`recent_closed` 3,500 rows → 50. (157 = 8+99+50, deduped across sections.)

## Verification

```
$ python3 -c "import py_compile; py_compile.compile('audit_trail/fetch_stock_prices.py', doraise=True)"
py_compile OK

$ PYTHONPATH=. python3 -m pytest tests/test_fetch_stock_prices_picks_dict.py -q
8 passed in 0.16s

$ PYTHONPATH=. python3 -m pytest tests/test_universal_pick_resolver.py -q
6 passed in 0.12s        # untouched, confirms no collateral
```

The headline test is `test_dict_shaped_payload_collects_active_pick`, which
fails on the pre-fix code (payload `picks` is a dict ⇒ 0 symbols) and passes now.

## Known defect EXPOSED, not fixed here (follow-up PR)

With symbols now flowing, the pre-existing classification weakness is visible.
Of the 157 collected symbols, 18 carry `asset_class='crypto'` in one of the picks
sections, split in **both** directions:

- **10 genuine crypto symbols routed at a stock database** (the exact failure
  mode from `gha-runtime-qa`): `ADA, AVAX, BNB, BTC, DOGE, DOT, ETH, LINK, SOL, XRP`.
- **8 mislabeled equities/ETFs that the fetcher therefore SKIPS**:
  `AMC, COIN, GME, MSTR, RIOT, TSLA, VNQ, XBI`.

Also collected with non-equity labels and worth a look in that PR: 7 `forex`
(`CEW, FXA, FXB, FXC, FXE, FXY, UUP` — these are currency **ETFs**), 5 `bond`
(`HYG, IEF, JNK, SHY, TLT` — bond **ETFs**), and Kalshi market slugs scored as
equity (`KXCPI-26NOV`, `WILL-CHINAS-2026-ANNUAL-GDP-GROWTH-YY-BE`).

Fixing that changes which symbols are priced — a routing change — so it is
deliberately excluded from this PR per the "picks-read path only" scope.

## Not claimed

- Not claimed: this improves pick quality or performance. It corrects which
  symbols are *attempted*; it says nothing about price accuracy.
- Not claimed: the 178 symbols all resolve. yfinance may still miss symbols; the
  only assertion here is that the picks are now *read*.
- Not claimed: the `|| echo` swallow at `audit-dashboard.yml:187` is fixed. It
  is still there; the new `WARN` lines now make the failure visible in the log,
  but the step still exits 0.
