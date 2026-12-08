# GHA job census: the scheduled run now censuses the review repo (GH_PAT-backed)

Date: 2026-12-08. Follow-up to `updates/2026-12-08-gha-job-census-tool.md`.

## What was broken

The census tool could already take `--repo` more than once, and the workflow already
documented a cross-repo mode, but **the `schedule:` trigger passed no repos**, so every
scheduled run censused only `eltonaguiar/findtorontoevents_antigravity.ca`.

That is the one repository where the workflow the census exists to flag does not live.
`hardening gates` lives in `eltonaguiar/antigravity_review_Nov192026`, and
`github.token` cannot read another repository's Actions. So the chronic flapper could
only be found by a human running the tool by hand against a local ledger — which is
exactly what happened on 2026-12-08 (31 of 38 verdicts, 81.6%). A scheduled census
that cannot see the workflow it was written for is a report about the wrong repo.

A second defect made the fix unsafe to ship: `collect_live()` raises `SystemExit` for
ANY unreadable repo, and the workflow runs under `set -euo pipefail`, so one repo the
token could not read (a PAT without access, a 404, a rate-limit) would have killed the
whole census and produced **no** report for the repo that was readable.

## What changed

`tools/gha_job_census.py`

* `--tolerate-repo-errors`: an unreadable repo is printed as a warning, recorded in a new
  `repos_skipped` list on the report (`[{"repo", "reason"}]`), and the remaining repos are
  still measured. Without the flag the first unreadable repo is fatal, as before.
* `print_summary` prints `repos:` and a `SKIPPED REPOS` block. A skipped repo is a named
  hole — never a silent drop, because "no row for that workflow" reads as "healthy".
* If no repo could be read the tool exits 2 instead of writing an empty, green-looking
  census.

`.github/workflows/gha-job-census.yml`

* `CROSS_REPOS` defaults to `eltonaguiar/antigravity_review_Nov192026` (override with the
  `GHA_CENSUS_CROSS_REPOS` repository variable, or with the `repos` dispatch input).
* The schedule now censuses this repo **and** the review repo, using
  `secrets.GH_PAT || github.token`. Without a PAT the extra repo is skipped with a
  `::warning::` rather than being censused with a token that cannot read it.
* Runs with `--tolerate-repo-errors`, and raises a `::warning::` when the summary contains
  `SKIPPED REPOS`, so a green census over one repo cannot look like a green census over
  the fleet.
* `actions/checkout@v6` / `actions/setup-python@v6` were already on the fleet floor.

## Verification

Local suite: `python3 tests/test_gha_job_census.py` — **32/32** (5 new cross-repo cases):

* each repo keeps its own rate (a flagged `hardening gates` in the review repo does not
  merge into this repo's rows);
* an unreadable repo is fatal without `--tolerate-repo-errors`;
* with it: exit 0, the skipped repo is in `repos_skipped` with the HTTP error as its reason,
  appears under `SKIPPED REPOS` in the summary, and the readable repo is still reported;
* every repo unreadable → exit 2 and no census file written;
* the workflow file itself carries the review repo, `secrets.GH_PAT`, the tolerate flag and
  a `schedule:` trigger — the wiring that makes the scheduled run able to flag it.

Live run against the real review repo (`gh` auth token, 40-run window, no writes to the
committed reports):

```
$ python3 tools/gha_job_census.py --repo eltonaguiar/antigravity_review_Nov192026 \
    --limit 40 --tolerate-repo-errors --print-summary
window: 40 runs / 4 workflows (2026-12-08T06:39Z -> 2026-12-08T12:34Z), 0 still in flight
repos: eltonaguiar/antigravity_review_Nov192026

FLAGGED WORKFLOWS (1):
  hardening gates  [eltonaguiar/antigravity_review_Nov192026]
    14/23 verdicts failed = 60.9%
    step: Class benchmarks come from the class panel, not a SPY proxy (11)
    step: EQ-05 re-scope gate (proxy claim withdrawn) (3)
```

The scheduled run itself will now produce that row.

## Finding while verifying (not fixed here)

The failure **shape** of `hardening gates` changed. The 03:24-05:51Z window failed 81.6% of
the time at `Render-time gate (fail closed)`; the 06:39-12:34Z window fails 60.9% at
`Class benchmarks come from the class panel, not a SPY proxy` (11 of 14) and `EQ-05
re-scope gate` (3). So the gate is still the chronic red workflow, but not for the P0
refusal that was diagnosed earlier: the class-benchmark panel check and the EQ-05 re-scope
gate are now what main is tripping on. That belongs in a separate card; this change only
makes the census able to see it without a human.
