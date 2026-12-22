# Known issues — accepted, not being fixed (2026-12-22)

Two red-adjacent findings are documented here and deliberately left alone. Both are recorded so
the next person does not re-investigate them, and so neither is quietly "fixed" by loosening a
gate or deleting data.

---

## KI-1 — Duplicated large blobs across 502 non-main branches (~7.9 GB wasted)

**Detected by:** `branch-large-file-dup-guard` (Sundays 06:19Z).

**Findings:** 38 blobs above 20 MB duplicated on >=3 branches. Largest:

- `docs/strategy_hub/all_trades.json` — 33.25 MB x 33 branches = **1064.2 MB** wasted
- `strategies_hub.json` — 905.2 MB wasted, 33 branches
- `trade_log.csv` — 754.6 MB wasted, 33 branches
- `0f5a136005...` — 661.4 MB wasted, 10 branches

**Why it is not being fixed here:** the remedy is deleting or merging stale branches, which is a
destructive repository-hygiene decision, not a code defect. The guard reports; a human decides.

**Why a "merged-only, therefore safe" list cannot be produced from this checkout:** the local
clone is shallow (451 commits of ~371k) and partial, so ancestry tests against `origin/main`
return zero merged branches — an artifact of the shallow history, not a fact about the branches.
Any deletion list needs a full (or `--unshallow`) clone.

**What is fixed:** the guard itself. It used to abort the whole scan on its first
`api.github.com` call with a bare `ERROR: HTTP Error 403: Forbidden` (run 50966307680), which is
indistinguishable from a permissions bug. `api_get()` now retries 403/429/5xx with exponential
backoff, honours `Retry-After`, and always prints the response body, so the next failure names
its cause. See `updates/2026-12-22-dup-guard-403-retry-and-diagnostics.md`.

**If this is ever actioned:** delete branches, not blobs from history. Rewriting history on a
repo with 371k commits would break every open branch and every downstream clone.

---

## KI-2 — CR-08 (and any hub row) cannot see the incomplete current month

**Detected by:** `strategy-exploration` panel-freshness gate, run 50936082899:

```
REGRESSION row=CR-08 symbol=BTCUSDT kind=symbol latest_exit 2026-12-08 -> 2026-11-24 (n 21 -> 217)
```

**Measured state** (`tools/cr08_acceptance_query.py` against `docs/strategy_hub/all_trades.json`):

- 217 CR-08/BTCUSDT trades, exits **2021-12-09 .. 2026-11-24**
- **0** trades closing in 2026-11-25 .. 2026-12-08

**Why it is not being fixed:** the upstream archive ends with the last *complete* month. The
window the gate flagged is the still-incomplete current month, so no regen can produce those
dates. The 21-trade build that "had" 2026-12-08 was built from the truncated funding cache that
was fixed on 2026-12-18; its tail was synthetic in effect. `n 21 -> 217` is the repair.

**Deliberately NOT done:**

- Not loosening the freshness gate.
- Not hand-restoring 19 trades that only ever existed in a broken build.
- Not adding an allowance beyond the one already in `strategy-exploration.yml` line 98, which
  names the truncated-cache cause explicitly.

**Acceptance test, so a green run is not mistaken for proof:**

```
python tools/cr08_acceptance_query.py            # exit 0 = trades present, 3 = window empty
python tools/cr08_acceptance_query.py --fail-if-empty   # flip to 1 once a partial-month source exists
```

**If this is ever actioned:** it needs a source that publishes intra-month Vision archive rows.
Until then, every regen will legitimately end at the last complete month.

---

## What these two are NOT

Neither is a reason to keep a workflow red forever. The dup-guard's *engine* is fixed and its
scheduled runs do not fail on findings (`FAIL_ON_FINDINGS` defaults to false on schedule,
true only on manual dispatch). The CR-08 gate passes on the repaired data with an explicit,
reason-bearing allowance. Both are stable; both are documented; neither blocks anything else.
