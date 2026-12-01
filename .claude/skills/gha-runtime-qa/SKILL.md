---
name: gha-runtime-qa
description: QA every GitHub Actions run in every terminal state (success, failure, cancelled, skipped, timed_out, neutral, stale, action_required) — not just "is it red". Covers skip taxonomy (a skipped step is usually a config bug), warning taxonomy (Node runtime deprecation, continue-on-error masking), symbol-lookup forensics (is a crypto symbol being resolved against a stock database?), and feed→GitHub-Pages integrity (is the published artifact actually the committed feed?). Works with zero API quota via the web census + annotation chain. Triggers — "/gha-runtime-qa", "QA the actions", "why is this workflow skipping", "are the symbol lookups failing", "is the Pages feed stale", "audit all run states". Aliases — gha-qa, runtime-qa, actions-qa.
---

# GHA Runtime QA — every run state, every signal

## What this skill is for (and what it is NOT)

This is a **runtime-state** QA skill. It answers: *for the runs that happened, what state
did each one end in, and what does that state hide?*

Do **not** re-implement these — they already exist and this skill composes them:

| Existing tool | Owns | Do not duplicate |
|---|---|---|
| `/check-gh-actions` skill + `tools/gha_health_audit.py` | R1–R12: chronic failures, jobs with no later success, stale badges | — |
| `tools/gha_quality_framework.py` | Q1–Q10 **static** analysis of workflow YAML | — |
| `tools/gha_stale_and_skipped_audit.py` | Bulk skip/stale census | — |
| `tools/gha_step_audit.py` | Per-step outcome extraction | — |
| `tools/gha_web_census.py` | **Quota-free** failure census from the web UI | — |
| `tools/gha_run_annotations.py` | **Quota-free** annotation text (this skill's chain) | — |
| `tools/gha_qa_symbols.py` | Symbol resolution + routing audit (CAT-A/B/C/D) | — |
| `tools/gha_raw_logs.py`, `gha_latest_prior_log_scan.py` | Raw logs (costs REST quota) | — |

This skill's unique contribution is the **state taxonomy**, the **defect-hunting reflexes**
under each state, and the **two chains** (quota-free introspection, feed→Pages integrity).

---

## Rule 0 — The six things a green check hides

A workflow can be green and still be broken. Always check all six:

1. **Skipped step** — `if:` false, path filter, matrix exclusion, `needs` skip.
2. **Masked failure** — `continue-on-error: true` or `|| echo "skipped (timeout/error)"`.
3. **Wrong-ref read** — the job reads a working tree that is not `origin/main`.
4. **Silent no-op** — the code runs, finds nothing, exits 0. (Most common. See §5.)
5. **Stale input** — the feed it consumed was never refreshed.
6. **Fabricated output** — a heuristic filled a field the data didn't have. (§6)

---

## 1. Run-state taxonomy

`gh` and the API distinguish these. Treat each as a distinct signal:

| State | Means | Usually a defect? |
|---|---|---|
| `success` | exit 0 | No — but check Rule 0 |
| `failure` | exit != 0 | Yes |
| `cancelled` | killed (concurrency, timeout, manual) | **Often yes** if `concurrency` `cancel-in-progress: true` is racing |
| `timed_out` | hit `timeout-minutes` | Yes — a timeout is a silent truncation, not a failure signal |
| `skipped` | job-level `if:`/`needs` skipped | Yes if you expected it to run |
| `neutral` | ran, reported nothing | Yes — check for `continue-on-error` |
| `stale` | no runner picked it up | Yes — infra |
| `action_required` | needs human approval | Yes if unprompted (usually a new permission) |
| `startup_failure` | YAML invalid | Yes — run `gha_quality_framework.py` |
| `queued` / `in_progress` / `waiting` | not terminal | Do not count in a failure census |

**Cancel-cascade is the highest-cost anti-pattern.** A `push:` trigger feeding a ~35-minute
job that queues faster than it drains produces an infinite cancel loop and burns the whole
concurrency group. This repo removed the `push:` trigger from `audit-dashboard.yml` on
2026-05-19 for exactly this reason (4-AI consensus). **Never re-add a `push:` trigger to a
long job without a concurrency group that cannot self-cancel.**

---

## 2. Quota-free introspection chain (use this FIRST)

When REST quota is exhausted (`remaining=0`), you can still read every failure — the run
pages are public HTML.

```bash
# 1. Census: find failing runs with no later success (no token, no API)
.venv/bin/python tools/gha_web_census.py --repo eltonaguiar/findtorontoevents_antigravity.ca \
    --out /tmp/census.json

# 2. Annotations: read the actual failure text of each unrecovered run
.venv/bin/python tools/gha_run_annotations.py --from-census /tmp/census.json
```

Output is `SEVERITY [step] message`, e.g.

```
ERROR [scan]       Sign-flip count regressed: 1 > 0 baseline. The resolver corruption is growing.
ERROR [emit]       push failed after 5 attempts
ERROR [freshness]  DB freshness RED -- genuine staleness in: resolver_outputs (minutes_stale=4431.3)
WARNING [build]    Node.js 20 actions are deprecated. actions/checkout@v4 ... forced to run on Node.js 24.
```

Census JSON schema (stable):

```
{generated_at, repo, source, window, mix,
 unrecovered: [{path, name, last_failure, run_id, last_success, failures, runs}],
 failure_runs: [{ts, name, id}]}
```

**Reflex:** a failure with `last_success: null` has *never* worked. That is a config bug, not
a flake — stop retrying it and read the YAML.

---

## 3. Skip taxonomy — a skipped step is a config bug until proven otherwise

Walk these in order. Each has a different fix:

1. **`if:` condition false** — most common. Check `github.event_name`, `github.ref`,
   `steps.<id>.outputs.*`. A condition on a step whose predecessor was skipped silently
   propagates.
2. **`paths:` / `paths-ignore:` filter** — the workflow did not trigger *at all*. Symptom:
   the run doesn't exist, not that a step skipped. **Trap:** a commit whose changed files
   match `paths-ignore` (or that carries `[skip ci]`) produces **no run**, so a deploy
   silently doesn't happen.
3. **`branches:` filter** — same, one level up.
4. **Matrix exclusion** — `exclude:` removed the combination. Check `strategy.matrix`.
5. **Job-level `needs` skip** — a dependency failed or was skipped; this job reports
   `skipped`, not `failure`, so failure-count dashboards miss it.
6. **`concurrency` cancellation** — reported `cancelled`. If the group is shared with a
   long job, your job may be the victim.

**The `[skip ci]` trap (this repo has been bitten):** a bot commit of generated data
carrying `[skip ci]` suppresses *every* push-triggered workflow, **including a GitHub Pages
deploy**. A feed can be perfectly fresh on `main` while the published site is days old.
Fix: add a `schedule:` cron to the deploy workflow so publication does not depend on a
push event. (`bestiejob` did this in commit `4cdf7b1`, 2026-11-03.)

---

## 4. Warning taxonomy — warnings are unowned failures

| Warning | What it hides |
|---|---|
| `Node.js 20 actions are deprecated` | Pins will hard-fail after removal. Bump to `@v5`/`@v4` as flagged. |
| `::warning::` annotation | Emitted by a script; **read it** with `gha_run_annotations.py` (severity `WARNING`). |
| `continue-on-error: true` | A real failure recorded as `neutral`. Grep the YAML for it; every one is an unowned failure. |
| `|| echo "skipped"` / `|| true` | **The swallow pattern.** The step exits 0 no matter what. |
| `DeprecationWarning` in pytest | Usually a dependency pin that will break the build later. |

**The swallow pattern is a live defect, not a convenience.** Worked example in this repo:

```yaml
# .github/workflows/audit-dashboard.yml:187
timeout 60 python audit_trail/fetch_stock_prices.py || echo "Stock price fetch skipped (timeout/error)"
```

This exits 0 unconditionally. The step's `outcome` is recorded at `:857`/`:882`, but nothing
gates on it. Result: the job has been green while the fetcher was broken (see §5).

---

## 5. Silent no-op hunting (the highest-yield technique)

**A script that runs, finds nothing, and exits 0 is worse than one that crashes.** Crashes
page you; no-ops don't.

The method: **trace the data contract, not the code.** Read what key the script reads, then
print what keys actually exist.

Worked example (`audit_trail/fetch_stock_prices.py`):

```python
for section in ['active_picks', 'closed_picks', 'picks']:
    items = payload.get(section, [])
    if not isinstance(items, list):
        continue          # <-- 'picks' is a DICT, so this `continue` fires
```

Real schema of `dashboard_payload.json`:

```
picks = {active: 10, recent_closed: 3500, active_raw: 4325, ueps_kpi: {...}, smart_picks: [...]}
```

`active_picks` and `closed_picks` **do not exist**; `picks` is a dict, not a list. Therefore
**every** `continue` fires and **zero pick symbols are collected** — the script fetches only
its **61 hardcoded tickers** out of 7,835 pick rows. It has been green the whole time because
of §4's swallow pattern.

**Checklist for any "fetches/enriches/updates" script:**
1. Print `type()` and `keys()` of the container it reads. Verify it is the shape assumed.
2. Assert a non-zero work count and **`exit 1` if zero**. A fetcher that fetched nothing must fail.
3. Confirm the CI invocation does not have `|| true` / `|| echo`.

---

## 6. Symbol-lookup forensics (is a crypto symbol hitting a stock DB?)

This was an explicit operator question: *"is it looking up a crypto against a stocks
database, or getting the slightly incorrect symbol name?"* The answer is **both**, and the
mechanism is a shape heuristic.

### 6a. Run the auditor

```bash
.venv/bin/python tools/gha_qa_symbols.py audit --json \
    --out reports/symbol_resolution_audit_$(date +%F).json
```

Measured 2026-12-01 on this repo:

```
PROVIDER_CALLS 1594   WITH_SYMBOL 1194
CAT-C 1448   CAT-B 1452   CAT-D 112   CAT-A 34
findings 19 (S1 11, S2 7)
```

Only **34 of 1,194** symbol-routed provider calls (≈2.8%) consult `asset_class` before
choosing a provider. **1,452 (≈91%) decide by symbol *shape***. That ratio *is* the bug.

### 6b. The routing taxonomy

- **CAT-A — asset-class aware.** Correct. `if asset_class == 'crypto': use exchange`.
- **CAT-B — symbol-shape heuristic.** `if s.endswith('USDT')`, `if len(s) <= 5 and s.isalpha()`.
- **CAT-C — hardcoded / unconditional.** Same provider regardless of class.
- **CAT-D — cross-class fallback.** A provider call inside a try/except with a *different
  class* provider in the same window.

### 6c. The precise collision mechanism

`audit_trail/missing_field_backfiller.py:141-160` (this copy **is** wired into production —
`audit_trail/dashboard_generator.py:17819` calls `backfill_picks`, which calls
`backfill_asset_class` at line 199):

```python
if 'USDT' in symbol or 'USDC' in symbol or 'BUSD' in symbol:
    return 'CRYPTO'
...
if len(symbol) <= 5 and symbol.isalpha():
    return 'EQUITY'          # <-- bare crypto falls here
return 'CRYPTO'
```

A crypto symbol stored **bare** (`SOL`, `LINK`, `APE`, `ATOM`, `VET`, `SUI`, `SEI`, `LTC`,
`TRX`, `AR`) is ≤5 alphabetic chars → labelled **`EQUITY`** → routed to yfinance/FMP →
returns the price of an **unrelated listed company**:

| symbol | also a real listing |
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

**Current blast radius (measured 2026-12-01, `dashboard_payload.json`):** 0 mislabels.
`pick['asset_class']` short-circuits the heuristic, and 0 of 7,835 rows lack it;
`picks.active` contains only 10 rows (all EQUITY/COMMODITY/BOND, no crypto). **But 68 crypto
rows elsewhere are stored bare, 14 of them collidable (`SOL` ×7, `LINK` ×7).** So this is a
**live landmine, not an active fire** — it detonates the first time a new scraper emits a
bare crypto symbol without `asset_class`.

> **Discipline:** do not report a latent bug as an active one. State the mechanism, state the
> measured blast radius, state what would make it fire. Over-claiming is how a real finding
> gets discounted.

### 6d. Spelling fragmentation (the "slightly incorrect name" half)

From the same audit (S2 findings):

- `crypto_data.db:klines.pair` — **312 instruments stored under 624 spellings (50% redundancy)**.
- **312 of 624** stored symbols are in a form `binance_rest` does **not** accept.
- `alpha_engine/config.py:CRYPTO_SYMBOLS` declares **124** symbols but **25 have no row in the
  crypto store under *any* spelling**.
- `audit_trail.db:pick_lifecycle_log.symbol` declares `mixed`, but **99.0%** are another class.
- `data/live_picks.db:live_picks.symbol` declares `mixed`, but **100%** are another class.

The declared universe and the stored universe are different universes. Canonical resolution
belongs in `tools/symbol_lookup.py` (`SYMBOL_ALIASES`); never add a fourth private
`endswith('USDT')` branch.

### 6e. Do NOT cite classification findings blind

`gha_qa_symbols.py`'s own `classify_asset` misfires on yfinance-form keys: it flagged
`CRYPTO_SYMBOLS` as *"contains 47 symbols of another class (37.9%)"*, but the keys are
`1INCH-USD`, `AAVE-USD`, `ARB11841-USD`, … — all crypto. `1INCH-USD` starts with a digit →
the classifier's `unknown_pair` bucket. **Verified by inspection: 0 real equity tickers.**
Report the *store-vs-declaration* counts (§6d), which are measured against real rows, not the
heuristic's verdict.

### 6f. State the population, or the number is not a number

Two agents measured the *same* two symbol defects on 2026-12-01 and disagreed by a consistent
**~10×**:

| defect | peer | me |
|---|---|---|
| bare crypto → stock source | 802 occ / 20 sym | 68 occ / 10 sym |
| non-crypto → crypto exchange | 5,032 occ / 207 sym | 440 occ / 96 sym |
| `^TNX` aimed at Binance | 410 | 0 |

Neither set is fabricated. The peer counted `ejaguiar1_stocks` (≈23,280 crypto rows); I counted
`audit_trail/data/dashboard_payload.json` (7,835 rows). Same mechanism, different denominator.
**A bare count with no named population is not evidence.** Always write the file, table, or
query the number came from, and never average or merge two populations into one figure.

Also: **check for defect sequencing before calling a defect active.** In this pair,
`fetch_stock_prices.py` first fails to read any picks at all (`active_picks`/`closed_picks`
absent, `picks` is a `dict`), so the downstream misrouting clause receives **zero input**. The
misrouting is real code and real risk, but its occurrence count is currently counterfactual.
Reporting 68 live misroutes when 0 flow is reporting a latent bug as active.

Worked pattern for "which population":

```bash
# name the file, then name the rows, then name the subset
python - <<'PY'
import json
p = json.load(open("audit_trail/data/dashboard_payload.json"))
for k in ("active_picks", "closed_picks", "picks"):
    v = p.get(k, "<ABSENT>")
    print(k, type(v).__name__, len(v) if isinstance(v, (list, dict)) else v)
PY
```

---

## 7. Feed → GitHub Pages integrity

A feed can be fresh in git and stale (or 404) on Pages. Check the three links separately.

```bash
# 1. Is the committed feed fresh? (ALWAYS read origin/main, never the working tree —
#    local clones here are often parked on stale branches)
git -C <repo> show origin/main:jobs.json | python -c 'import json,sys; d=json.load(sys.stdin); print(len(d), d[0].get("title","")[:60])'

# 2. What does the live site serve?
curl -s -o /dev/null -w '%{http_code} %{size_download}\n' https://<owner>.github.io/<repo>/

# 3. Do they match on BYTE SIZE? (a strong, cheap equality test)
git -C <repo> show origin/main:public/index.html | wc -c
```

Rules:

- **Byte-size match is a strong signal the site is current**; a mismatch is a strong signal it
  isn't. A `404` with a constant `9115`-byte body = Pages has no artifact for that path —
  configuration, not content.
- **`gh api repos/<o>/<r>/pages`** tells you `source.branch` + `status`. If `source.branch` is
  a `gh-pages` *branch* while the workflow uploads an *artifact*, they are two different
  publication paths and one of them is not live. Resolve this before declaring anything fixed.
- **Never declare a feed broken or fixed from a single probe.** A Pages redeploy produces a
  real window of 404s. Re-probe across minutes and across subpaths (`/index.html`,
  `/jobs.json`) before concluding.
- **Grep for `[skip ci]` on any bot commit touching a published path.** If the deploy is
  push-triggered, `[skip ci]` means the deploy never ran. Require a `schedule:` cron.

---

## 8. Worked failures from 2026-12-01 (copy the shape, not the conclusions)

| Workflow | State | Real cause (from annotation, zero quota) | Class |
|---|---|---|---|
| Sign-Coherence Gate | failure | `Sign-flip count regressed: 1 > 0 baseline.` `scan exit 1 — 0=clean, 1=flips found` | guard working as designed → fix the *source_system*, not the gate |
| DB Freshness Guardian | failure | `resolver_outputs minutes_stale=4431.3`; `backtests minutes_stale=291232.0 (last 2026-05-13)` | **genuine staleness** — a 202-day-old table being treated as live |
| CI | failure | `build` exit 1 + Node 20 deprecation warning | mixed: real failure + §4 warning debt |
| Gate Config Emit | failure | `emit: push failed after 5 attempts` | git-level; concurrent commits racing |
| bestiejob `Gap channels` | failure ×5, **never** succeeded | uniform **exit 128** | exit 128 = git-level failure, not the scraper → read the YAML |

---

## 9. Reporting contract

Every finding must carry four fields or it does not ship:

1. **State** (from §1) and **severity** (from the annotation, not your guess).
2. **Measured number** — counts, ratios, byte sizes. Never "seems broken".
3. **Blast radius** — how many rows/calls actually hit it *today*, labelled
   **active** vs **latent**.
4. **Reproducer** — the exact command that re-derives the number.

And one standing rule from this repo's history: **a verdict written into a field nothing
reads is not a verdict.** If a QA tool computes an outcome, something downstream must gate on
it — otherwise the `outcome` env var at `:857` is decoration.

---

## 10. Quick reference

```bash
# zero-quota failure census + annotations
.venv/bin/python tools/gha_web_census.py --repo <o>/<r> --out /tmp/census.json
.venv/bin/python tools/gha_run_annotations.py --from-census /tmp/census.json

# one run's annotations
.venv/bin/python tools/gha_run_annotations.py --repo <o>/<r> --run <id>

# symbol forensics
.venv/bin/python tools/gha_qa_symbols.py sources
.venv/bin/python tools/gha_qa_symbols.py routing
.venv/bin/python tools/gha_qa_symbols.py audit --json --out reports/symbol_resolution_audit_$(date +%F).json

# static YAML quality (Q1-Q10) — no network
.venv/bin/python tools/gha_quality_framework.py

# chronic-failure health (R1-R12)
.venv/bin/python tools/gha_health_audit.py

# ALWAYS export before running anything that imports tools.* or alpha_engine.*
export PYTHONPATH=.
```

**Never** fetch `xkcd.com`. **Never** run `check_active_picks.py` or
`alpha_engine/smart_picks_engine.py` unprompted.
