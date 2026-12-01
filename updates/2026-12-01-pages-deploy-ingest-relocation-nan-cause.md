# Three fixes: Pages deploy mode, ingest relocation, and the NaN source

**Date:** 2026-12-01
**Commits:** see `git log` for this file's date

---

## 1. The Rise of the Claw deploy could never succeed (config mismatch, not a flake)

### What was broken

`deploy-riseoftheclaw.yml` built a site into `_site/`, uploaded it with
`actions/upload-pages-artifact@v4`, and published with `actions/deploy-pages@v4`.
It failed every run:

```
Found 0 artifact(s) - No artifacts named "github-pages" were found for this workflow run
```

`deploy-pages` is the GitHub **Actions** Pages API. This repository's Pages site is
configured:

```json
"build_type": "legacy",
"source": {"branch": "gh-pages", "path": "/"}
```

A branch-sourced site cannot be published by the Actions API. Four other workflows
(`deploy-bestiejob-page.yml`, `fix-battleground.yml`, `live_tracker.yml`,
`stale-branch-cleanup.yml`) already publish by pushing to `gh-pages`;
`deploy-riseoftheclaw.yml` was the only one using `deploy-pages`.

### The retry made it worse (worth remembering)

I first called this transient and reran the failed jobs, as `research/GHA_HEALTH_AUDIT_2026-12-01.md`
§1b had recommended. The second failure was:

```
Found 2 artifact(s) - Multiple artifacts named "github-pages" were unexpectedly found
```

Rerunning a `deploy-pages` job **re-uploads its artifact**, so the run then holds
two. For this failure class a retry is not neutral — it is a second artifact.

### What changed

Replaced both Pages actions with a rebase-safe commit into `gh-pages`, matching
`deploy-bestiejob-page.yml`:

- `git worktree add --detach /tmp/ghp origin/gh-pages`
- `cp -a _site/. /tmp/ghp/` — **merges**, so paths this build does not produce
  (`bestiejob/`, live_tracker's output) keep their files
- `touch .nojekyll`, commit with `[skip ci]`, push `HEAD:gh-pages`
- retries with `git pull --rebase` on rejection, because the other publishers can
  push mid-run
- dropped `pages: write`, `id-token: write`, and the `github-pages` environment
  (that environment and its `page_url` output were tied to `deploy-pages`)

Nothing is deleted from `gh-pages`. A renamed page leaves a stale copy behind —
the safe direction to fail.

### Verified

- `python3 -c "yaml.safe_load(...)"` parses the workflow.
- The deploy step is a straight port of a pattern already running in this repo
  (`deploy-bestiejob-page.yml`), not newly invented.
- **Not verified:** an actual successful deploy. That needs a push to run it, which
  this session cannot do.

---

## 2. The forward-observations ledger could never accrue from CI

### What was broken

`forward-observations-ingest.yml` runs six-hourly, has a configured secret, and the
ledger never grew. The watchdog correctly went red.

The secret was never the problem. `forward_observations_ingest.py` reads through
`tools.stamp_entry_conditions`, which connects to **`ejaguiar1_stocks`** — and that
database accepts connections only from the 50webs host. A GitHub runner therefore
holds a valid password and is still refused.

The same shape of problem as the frozen `ejaguiar1_backtests` table: **both
pipelines depend on a database CI cannot reach.** They looked like two unrelated
failures and are one.

### What changed

- **`scripts/db_read_runner.php`** — read-only endpoint deployed onto the 50webs
  host. Three fixed operations (`cohort`, `hydrate`, `bars`), no caller-supplied
  SQL, `table` checked against an allowlist, token-gated, and it refuses to run if
  the deploy-time token was not injected (fails closed).
- **`tools/db_http_reader.py`** — client exposing the same three shapes as the
  pymysql path, with the type normalisation PHP needs (everything comes back as a
  string; the ingest does `int(p["id"])` and float arithmetic on prices).
- **`alpha_engine/forward_observations_ingest.py`** — `collect()` and `ingest()`
  take an optional `reader`; `--source-url` / `--source-token` (or
  `$FORWARD_READ_URL` / `$FORWARD_READ_TOKEN`) select it. The report records
  `read_via` so a ledger row can be traced to the path that produced it.
- **`forward-observations-ingest.yml`** — deploys the endpoint over FTP with the
  token and password injected at deploy time, pings it, then ingests through it.
  The token travels in the POST body, not the query string, so it stays out of
  access logs.

### Verified

- `php -l scripts/db_read_runner.php` — no syntax errors.
- Both workflows parse as YAML.
- `pytest -k "feature_signal or forward_observ"` — 55 passed, 6 skipped.
- **Not verified:** the endpoint running on 50webs. It needs the FTP secrets and a
  workflow run. The ping step fails the job loudly if the endpoint does not answer.

---

## 3. Why a `feature_signals` value was non-finite (the cause, not the symptom)

### What was broken

`audit_dashboard/data/feature_signals_latest.json` on `origin/main` contained three
bare `NaN` tokens, all on `relative_momentum_6m` for **XLK, XLF, XLV**
(`etf_sector_rotation`). Python's `json.dumps` writes them happily and
`json.loads` reads them back; the JSON spec and every other parser rejects them, so
the audit CI failed.

### The cause

`_momentum_6m` computed `(last_close / close_126_bars_ago) - 1.0`, guarding only
`if p_t_minus_6 <= 0`. yfinance returns `NaN` closes for some tickers (halted,
failed adjustment), and **`NaN <= 0` is False**, so a `NaN` last close sailed
through the guard and came out as `NaN`.

### The bigger problem the JSON was hiding

The same module ranks sectors with:

```python
ranked = sorted(qualified, key=lambda s: -rel_mom[s])
```

NaN comparisons are all False, so a NaN competitor receives an **arbitrary rank**
instead of being excluded. Demonstrated:

```
old sort key order: ['XLV', 'XLK', 'XLF']   # NaN XLK ranked 2nd, ahead of XLF at 0.05
finite-only order : ['XLV', 'XLF']
```

A sector with a broken price series could have been selected into the rotation
basket. The invalid JSON was the *symptom that got noticed*; the ranking corruption
was silent and would have survived the sanitiser in commit `bf5775cbf37d`, which
converts NaN to null and leaves the ordering untouched.

### What changed

`_safe_ret(numer, denom)` in `tools/feature_signals/etf_sector_rotation.py` rejects
non-finite inputs *and* a non-finite result, returning `None` so the symbol is
dropped from both `abs_mom` and `rel_mom`. Both momentum helpers route through it.

### Verified

| case | result |
|---|---|
| NaN last close | `None` (was `NaN`) |
| clean 10% gain | `0.1` |
| all-NaN 12-1 series | `None` |
| series too short | `None` |

---

## Still open

- The Pages fix needs one push/run to prove it deploys.
- The 50webs endpoint needs `FTP_*` and `DB_SCRIPT_TOKEN` secrets; until then the
  ping step fails loudly rather than ingesting silently.
- The sanitiser in `bf5775cbf37d` is still the safety net for any *other* emitter
  that produces a non-finite value — this fix removed one known source, not the
  class.
