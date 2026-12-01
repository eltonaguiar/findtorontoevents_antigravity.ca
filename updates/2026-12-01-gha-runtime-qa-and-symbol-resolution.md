# GHA Runtime QA + Symbol-Resolution Audit (2026-12-01)

**Scope:** GitHub Actions runtime-state QA across three repos, symbol-lookup forensics
(crypto-vs-stock misrouting), and feed→GitHub-Pages integrity.
**Goal advanced:** Goal #1 (per-asset-class performance on `/audit`) — via measurement integrity.
**Mode:** GitHub REST quota was **exhausted** (`0/5000`) throughout. Everything below was
obtained with **zero API calls**.

---

## 1. What was broken

### 1.1 `audit_trail/fetch_stock_prices.py` collects **zero** pick symbols (ACTIVE defect)

The script reads three payload sections that do not exist in the current schema:

```python
# audit_trail/fetch_stock_prices.py:68
for section in ['active_picks', 'closed_picks', 'picks']:
    items = payload.get(section, [])
    if not isinstance(items, list):
        continue          # <-- fires for ALL THREE sections
```

Real schema of `audit_trail/data/dashboard_payload.json`:

```
picks = { active: 10, recent_closed: 3500, active_raw: 4325, ueps_kpi: {...}, smart_picks: [...] }
```

- `active_picks` → absent
- `closed_picks` → absent
- `picks` → present but a **dict**, so `isinstance(items, list)` is `False`

Result: **not one of the 7,835 pick rows contributes a symbol.** The script fetches only its
**61 hardcoded tickers** (`:82-93`). It has reported success the entire time because the CI
invocation swallows the outcome:

```yaml
# .github/workflows/audit-dashboard.yml:187
timeout 60 python audit_trail/fetch_stock_prices.py || echo "Stock price fetch skipped (timeout/error)"
```

The step's `outcome` is recorded at `:857`/`:882` but **nothing gates on it**. This is a
textbook §4/§5 defect from the new skill: a silent no-op under a green check.

**Second-order bug:** the same block's fallback admission rule is shape-based —

```python
if ac in ('equity','stock','etf','futures') or (
    sym and not sym.endswith('USDT') and '-USD' not in sym
    and len(sym) <= 5 and sym.isalpha()):
```

If the section names were fixed *without* fixing this clause, bare crypto tokens (`SOL`,
`LINK`, `APE`, `ATOM`, `VET`, `SUI`, `SEI`, `LTC`, `TRX`, `AR`) would be routed to
yfinance/FMP as equities. **Fix both together.**

### 1.2 Live landmine: `backfill_asset_class()` labels bare crypto as `EQUITY`

`audit_trail/missing_field_backfiller.py:141-160` — and this copy **is** wired into
production via `audit_trail/dashboard_generator.py:17819` → `backfill_picks()` → line 199.

```python
if len(symbol) <= 5 and symbol.isalpha():
    return 'EQUITY'          # <-- bare crypto falls here
return 'CRYPTO'
```

Any crypto symbol stored **bare** and ≤5 alphabetic chars is labelled `EQUITY` and then
priced off a stock API. Each of these collides with a real listed company:

| crypto | resolves to (if treated as equity) |
|---|---|
| `SOL` | Emeren Group (NYSE) |
| `LINK` | Interlink Electronics (NASDAQ) |
| `LTC` | LTC Properties (NYSE) |
| `AR` | Antero Resources (NYSE) |
| `TRX` | TRX Gold (NYSE-A) |
| `VET` | Vermilion Energy (NYSE) |
| `ATOM` | Atomera (NASDAQ) |
| `SUI` | Sun Communities (NYSE) |
| `SEI` | Solaris Energy Infrastructure (NYSE) |
| `APE` | AMC Preferred (NYSE) |

**Measured blast radius — LATENT, not active:**

- 0 of 7,835 payload rows lack `asset_class` (the `if pick.get('asset_class')` short-circuit
  holds), so the heuristic never fires today.
- `picks.active` contains only 10 rows, all `EQUITY`/`COMMODITY`/`BOND` — no crypto.
- **But 68 crypto rows elsewhere are stored bare, 14 of them collidable (`SOL` ×7, `LINK` ×7).**

So: not an active fire, but it detonates the first time a new scraper emits a bare crypto
symbol without `asset_class`. **Recording it as latent is the honest call** — overstating a
latent bug as active is how a real finding gets discounted.

### 1.3 Symbol-spelling fragmentation (the "slightly incorrect symbol name" half)

From `tools/gha_qa_symbols.py` (`reports/symbol_resolution_audit_2026-12-01.json`):

| Finding | Number |
|---|---|
| `crypto_data.db:klines.pair` — instruments under multiple spellings | **312 instruments / 624 strings (50% redundancy)** |
| Stored symbols in a form `binance_rest` does not accept | **312 of 624 (50%)** |
| `CRYPTO_SYMBOLS` declared (124) with **no row in the crypto store under any spelling** | **25** |
| `audit_trail.db:pick_lifecycle_log.symbol` declares `mixed`, actually one other class | **99.0%** |
| `data/live_picks.db:live_picks.symbol` declares `mixed`, actually one other class | **100%** |
| Provider calls routed by symbol **shape** rather than `asset_class` | **1,452 of 1,594** |
| Provider calls that are asset-class aware (CAT-A) | **34** (≈2.8%) |

The 1,452-vs-34 ratio **is** the bug: ~91% of symbol routing is a `endswith('USDT')` /
`len<=5 and isalpha()` guess.

### 1.4 `bestiejob` GitHub Pages "404" — it was a **case-sensitivity** error in my own probing

Previously reported as "Pages live 404, unresolved". **Root cause: wrong URL case.**

| URL | Status |
|---|---|
| `https://eltonaguiar.github.io/BESTIEJOB/` | **200 — renders, 4,196 postings** |
| `https://eltonaguiar.github.io/bestiejob/` | **404** (GitHub's default 404 page) |

GitHub Pages project-site paths are case-sensitive; the repo is `BESTIEJOB`. The constant
9,115-byte body was GitHub's own 404 page, not an empty artifact. **No Pages defect exists.**

Residual finding: the live footer reports **4,196 postings** while `origin/main:jobs.json`
holds **4,723** records → the deployed artifact is **~527 records behind** = *latent
staleness*, to be confirmed with `curl -sI` + a record diff. Mitigation is already in place:
`pages.yml` on `origin/main` carries `cron: '35 * * * *'` (commit `4cdf7b1`, 2026-11-03) with
a comment explaining that `[skip ci]` on hourly scan commits otherwise meant a data-only push
never triggered a redeploy.

**Trap:** the stale local working tree in `/home/eaguiar2015/bestiejob` (branch
`hermes/scan-refresh-2026-11-05`) lacks both `jobs.json` in `paths:` and the whole
`schedule:` block. Anyone deploying or auditing from that tree reintroduces the bug.

---

## 2. What was changed

### 2.1 New: `tools/gha_run_annotations.py`

Extracts **failure annotation text, severity, and step name** from GitHub Actions run pages
with **zero API quota** — the mitigation for exhausted REST quota. Companion to the existing
`tools/gha_web_census.py`.

```bash
.venv/bin/python tools/gha_web_census.py --repo <o>/<r> --out /tmp/census.json
.venv/bin/python tools/gha_run_annotations.py --from-census /tmp/census.json
# or a single run:
.venv/bin/python tools/gha_run_annotations.py --repo <o>/<r> --run <id>
```

The parsing detail that took three attempts: the annotation text is the **first `<div>`
directly inside** the `annotation-message.annotationContainer` div — not a `<span>`, and not
the `annotation--contracted` container itself (appending `annotation--contracted">` to the
message was the failure mode of attempt 1).

### 2.2 New: `.claude/skills/gha-runtime-qa/SKILL.md`

A **methodology** skill, deliberately not duplicating existing tooling. It composes
`check-gh-actions`, `gha_quality_framework.py` (Q1–Q10), `gha_health_audit.py` (R1–R12),
`gha_web_census.py`, `gha_run_annotations.py`, and `gha_qa_symbols.py`, and contributes what
none of them cover:

- **Rule 0 — the six things a green check hides** (skipped step, masked failure, wrong-ref
  read, silent no-op, stale input, fabricated output).
- **Full run-state taxonomy** including `cancelled`, `timed_out`, `neutral`, `stale`,
  `action_required`, `startup_failure` — with the cancel-cascade anti-pattern.
- **Skip taxonomy** (6 ordered causes: `if:`, `paths`/`branches` filter, matrix exclusion,
  `needs` skip, `concurrency` cancellation) and the `[skip ci]` Pages trap.
- **Warning taxonomy** (Node-20 deprecation, `::warning::`, `continue-on-error`, the
  `|| echo` swallow).
- **Silent-no-op hunting** — trace the *data contract*, assert non-zero work count, `exit 1`
  if zero.
- **Symbol forensics** — CAT-A/B/C/D, the collision table, and the discipline rule in §2.3.
- **Feed→Pages integrity** — byte-size equality test, `source.branch` vs artifact, "never
  conclude from a single probe".
- **Reporting contract** — every finding needs state + measured number + blast radius +
  reproducer, labelled **active vs latent**.

### 2.3 A discipline rule added after a false positive

`gha_qa_symbols.py`'s own `classify_asset` flagged `CRYPTO_SYMBOLS` as *"contains 47 symbols
of another class (37.9%)"*. **Verified false:** the keys are `1INCH-USD`, `AAVE-USD`,
`ARB11841-USD`, … — all crypto. `1INCH-USD` starts with a digit → the classifier's
`unknown_pair` bucket. Independent check: **0 real equity tickers**.

So the skill now says: cite the **store-vs-declaration** counts (measured against real rows),
not the classifier's verdict. I nearly published a fabricated contamination finding.

---

## 3. How it was verified

| Claim | Verification |
|---|---|
| `fetch_stock_prices.py` collects 0 pick symbols | `grep -n "active_picks\|isinstance(items"` → `:68`,`:70`; payload schema printed: `picks` is a dict with `active`/`recent_closed`/`active_raw` |
| Only 61 hardcoded tickers | `sed -n '82,93p' ... \| grep -o "'[A-Z]\{1,6\}'" \| wc -l` → **61** |
| CI swallows it | `grep -n "fetch_stock_prices" .github/workflows/audit-dashboard.yml` → `:187` has `\|\| echo`; `:857`/`:882` record outcome but nothing gates |
| Backfiller is wired | `grep -rn backfill_asset_class` → `dashboard_generator.py:17819` → `missing_field_backfiller.py:199` → `:158` rule |
| Backfiller blast radius = 0 today | Scripted the exact `infer()` rule over 7,835 payload rows → 0 missing `asset_class`, 0 fabricated `EQUITY` on `active` |
| 68 bare crypto rows, 14 collidable | Scripted count over `active`+`recent_closed`+`active_raw` → `SOL`×7, `LINK`×7 among 68 |
| `CRYPTO_SYMBOLS` has 0 equity tickers | Brace-matched dict literal → 121 top-level keys vs a 62-ticker equity set → **0 hits** |
| bestiejob Pages is 200 | `curl` `/BESTIEJOB/` → **200 rendered**; `/bestiejob/` → 404 |
| `/audit2` is a real deployed page | `grep -n audit2 .github/workflows/audit-dashboard.yml` → deploys `audit2.html` + `audit2.js` + `audit2_forward.json` at `:1355-1560` across all 3 sites |
| `class-verdict-gate.yml:52` is a fail-open gate | **REJECTED** — the step is named "Report stored vs re-derived (informational)"; the real gate `verdict_drift_gate.py` at `:51` is unswallowed |

All measurements were re-derived locally; none are quoted from another agent's summary.

---

## 4. Corrections to incoming findings (verified, then downgraded)

A dispatched review reported three headline defects. Two passed, one did not:

| Reported | Verdict |
|---|---|
| `class-verdict-gate.yml:52` — "a gate whose purpose is to fail closed, fails open" | **Overstated.** Line 52 is a step explicitly named *"(informational)"*. The actual gate (`:51 verdict_drift_gate.py`) has no `\|\| true`. Cosmetic, not critical. |
| `/audit2` is "a dead link … no file … anywhere in git history" | **Wrong target.** That claim describes the *review repo's* site. On `findtorontoevents.ca`, `audit2.html` is deployed by `audit-dashboard.yml:1355-1560`. |
| bestiejob Pages 404 | **Reclassified — no defect.** Cause was wrong URL case (`bestiejob` vs `BESTIEJOB`). |

Kept (independently corroborated): 330 `continue-on-error: true` across 82 files; 751 `|| true`
across 208 files; ~135 workflow files with no `timeout-minutes`; `needs:` skip-propagation in
`worldclass-pipeline.yml`.

**Lesson:** a subagent's finding is a lead, not a fact. Verify the specific line before
promoting it to a defect — especially when the claim is dramatic.

---

## 5. Honest scoreboard (unchanged, Goal #1)

Do **not** read §1–§4 as progress on profitability. Per `audit_dashboard/data/pf_registry.json`
(`by_asset_class_policy_clean_net`, `canonical_view` at `:231`, array from `:752`) and
`reports/PER_CLASS_BATTERY_2026-12-01.md` (*"0 of 6 asset classes at Tier-2"*):

| Class | n | WR% | PF | MDD% | single_source_pct | artefact |
|---|---|---|---|---|---|---|
| CRYPTO | 23,280 | 41.08 | 0.2606 | 100.09 | 0.9590 | **true** |
| FOREX | 456 | 34.87 | 0.2642 | 99.9996 | 0.8487 | **true** |
| EQUITY | 212 | 37.26 | 0.5093 | 99.9934 | 0.9151 | **true** |
| COMMODITY | 26 | 30.77 | 0.2897 | 52.81 | 0.3462 | false |
| ETF | **29** | **58.62** | **1.8227** | 98.56 | 0.4828 | false |
| BOND | 2 | 100.0 | `null` (no losses) | 0.0 | 0.5000 | false |

**0 of 6 at Tier-2.** ETF is the sole near-miss — clears PF (1.82 > 1.5) and WR (58.6% > 50%)
but fails on MDD (98.56% ≫ 20%) and on the n ≥ 30 admissibility floor. No class satisfies
**n ≥ 100 and PF > 1.3**. Every row carries `display_tier: "discovery"` and
`promotion_eligible: false`.

The MDD figures of ~98–100% should themselves be treated as suspect: this repo has a known
"summed returns are not drawdown" artefact, and a 98.56% MDD on a 29-trade ETF book is more
likely a computation defect than a real wipeout. **Resolve the MDD definition before citing
ETF as a near-miss.**

---

## 6. Follow-ups (not done here)

1. **Fix `fetch_stock_prices.py` §1.1** — read `picks['active']` + `picks['recent_closed']`,
   replace the shape clause with `asset_class`, assert non-zero symbol count, `exit 1` on zero,
   and drop the `|| echo` swallow at `audit-dashboard.yml:187`.
2. **Harden `backfill_asset_class()`** — replace `len<=5 and isalpha()` with a membership test
   against the crypto universe, and **log** every fabricated label so it is never silent.
3. **`CRYPTO_SYMBOLS` vs crypto store** — 25 declared symbols resolve nowhere; reconcile via
   `tools/symbol_lookup.py` `SYMBOL_ALIASES`, not a fourth private `endswith('USDT')` branch.
4. **Confirm bestiejob staleness** — `curl -sI` Content-Length vs 5,417,547 B, and diff the
   live record count against `origin/main:jobs.json`.
5. **Resolve the MDD definition** before any ETF promotion discussion.
6. **`audit_trail` backfiller is the last line of defence, not the first** — the real fix is
   making sources emit `asset_class` at the boundary.

---

## Provenance

Every number above is reproducible from the repo at this commit:

- `tools/gha_web_census.py`, `tools/gha_run_annotations.py`, `tools/gha_qa_symbols.py`
- `audit_trail/data/dashboard_payload.json` (7,835 pick rows)
- `audit_dashboard/data/pf_registry.json:231,752+`
- `reports/symbol_resolution_audit_2026-12-01.json`
- `reports/PER_CLASS_BATTERY_2026-12-01.md`, `reports/PER_ASSET_CLASS_VERDICTS_2026-12-01.md`
- `.claude/skills/gha-runtime-qa/SKILL.md`

**Least survivable number:** the **25 of 124** `CRYPTO_SYMBOLS` entries with no row in the
crypto store under **any** spelling. If that is right, one fifth of the declared crypto
universe cannot be priced from our own data, and any measurement covering it is measuring a
hole. It is also the cheapest number to re-derive and the first I would re-check.
