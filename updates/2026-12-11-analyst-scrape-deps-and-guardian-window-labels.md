# 2026-12-11 — analyst scrape dependency, guardian false "never_run" labels

## #2118 — the Reddit last-resort path was dead code, and said the wrong thing

`predictions/requirements.txt` asked for bare `scrapling>=0.2.0`. scrapling 0.5.3 exposes
`Fetcher` only through a lazy import (`scrapling/__init__.py` `_LAZY_IMPORTS` →
`scrapling.fetchers`), which needs the optional fetcher deps (`curl_cffi`,
`browserforge`). Without them, `from scrapling import Fetcher` raises `ImportError`, and
`predictions/scrapers/reddit_scraper.py:402` turned that into
`print("Scrapling not available for r/...")` — asserting the package was absent when it
was installed but incomplete.

- requirement now asks for `scrapling[fetchers]>=0.2.0`
- the `except ImportError` branch prints the exception text, so the next break names the
  missing dependency instead of hiding it

Note: this is only the dependency half of #2118. The workflow-side `git add` abort is
already fixed on main (#2126). Whether predictions now extract is only provable by a
live `analyst-tracker` run — not claimed here.

## #1966 A — 208 of 440 workflows were labelled `never_run` on a sampling artefact

`evaluate_workflow_health` builds `latest_by_workflow` only from the runs it loaded, and
`load_runs` fetches `FAILURE_GUARD_PAGES=6 × 100 = 600` runs. This repo produces ~188
runs per 30 minutes, so that sample is a ~1.6-hour lookback. A workflow whose last run is
older than the window had no entry and was emitted with `reason: "never_run"` — a claim
about the workflow, when it was a fact about the sample.

Now:

- `reason: "not_in_window"`, plus `window_hours` (computed from the oldest run actually
  loaded) and a `note` saying this is not evidence the workflow never ran
- the age-based branch is unchanged (`latest_run_older_than_<N>h`)

## #1966 B — reruns retried failures no attempt could clear

Added `FAILURE_GUARD_EXCLUDE_SIGNATURES`: comma-separated substrings matched against the
names of the run's failed steps (one `/jobs` call per candidate, no log download). A
match skips the rerun with an explicit `rerun_message`. The workflow env leaves it empty
by default — it is a knob for persistent upstream outages, not a policy change.

## Verification

- `pytest tests/test_actions_failure_guardian_window.py -q` → 4 passed
- `py_compile scripts/actions_failure_guardian.py predictions/scrapers/reddit_scraper.py` → OK
