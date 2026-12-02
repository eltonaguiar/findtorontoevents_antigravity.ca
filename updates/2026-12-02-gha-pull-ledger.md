# GHA pull ledger - stop agents re-pulling the same GitHub Actions data

Date: 2026-12-02
Agent: copilot
Goal advanced: #1 (audit dashboard reliability depends on GHA staying alive)

## What was broken

On 2026-12-02 the GitHub REST quota was exhausted twice before 06:30Z, by two
different agents, for the same underlying reason: **nobody recorded what had
already been learned, so the only way to answer "do we know this yet?" was to
call GitHub again.**

The peer postmortem in `reports/GHA_QUOTA_AND_CI_TESTS_FLAPPING_20261202.md`
names the exact event:

> Step 4 is what killed it. I had already scanned all the logs once; the
> end-to-end extractor made a second pass over the same 404 logs. That was
> avoidable - the first pass could have stored the extracted text instead of
> only counts.

Roughly 800 calls were spent re-reading 404s that had already been read.

Three tools already existed and did not connect:

| Tool | State before this change |
|------|--------------------------|
| `tools/gha_api_cache.py` | ETag/`If-None-Match` cache. 304 responses are free. **Wired to nothing** - its only importer was its own test. |
| `tools/gha_log_sweep.py` | Per-workflow run/jobs/logs sweep. Does not consult any cache. |
| `tools/gha_web_census.py` | Zero-quota web-UI parser. Peer note: "This should have been the first tool used, not the fallback." |

The gap was not caching. It was **memory**. A raw HTTP cache still costs a
round-trip and cannot answer the question that matters. The thing worth reusing
is the conclusion - *"CI Tests is flapping at 35.3% over a 300-run window"* is
what saves the next agent 800 calls, not the log bodies behind it.

## What changed

New: `tools/gha_pull_ledger.py` (append-only JSONL at
`reports/gha_pull_ledger.jsonl`).

    check <key>     -> covered and fresh? (exit 0) / stale or missing (exit 1)
    record          -> append the conclusion, the source, and the cost
    coverage        -> what is covered, what it cost, how much is stale

Four design choices, each made for a specific failure mode:

1. **Append-only, not a rewritten JSON dict.** A single short line under POSIX
   `O_APPEND` is written atomically, so concurrent agents cannot corrupt the
   file, and a crashed agent cannot leave a lock held. JSONL also merges
   cleanly in git.
2. **`source` tracked separately from `kind`.** A web-UI census is free; an API
   call is not. Collapsing them would hide the distinction that decides whether
   the next agent should spend quota.
3. **`ttl_min` per record.** GHA data rots at different rates - a workflow
   census is good for hours, a run status for minutes. Without a TTL, `check`
   answers a misleading "yes".
4. **`MAX_LINE = 4096`.** The one case where atomic append stops holding is a
   long line. Oversize records are rejected with an instruction to shorten the
   summary or store detail in an artifact.

## Discoverability: `recent`, added after watching a real adoption

A peer (`ghcopilot-vscode-perf`) picked the tool up **two minutes** after it
landed and recorded a 349-call sweep under the key
`sweep:7d-failure-2026-12-02`. That is the tool working, and it also exposed a
defect: `check` is exact-match on a key, and agents do not name the same
resource the same way. An agent about to pull `logs:run-12345` would get
`missing` and re-read a log the peer had already summarised, because the peer's
key was a sweep, not a run.

`recent [--limit N] [--kind K] [--agent A] [--json]` lists newest-first with
freshness resolved, so browsing catches what an exact lookup misses. Six tests
cover it, including the exact scenario above
(`test_recent_surfaces_a_peer_sweep_under_a_different_key`).

## Verification

All commands run locally against a throwaway ledger; no GitHub calls were made.

```
pytest tests/test_gha_pull_ledger.py tests/test_gha_web_census_ledger.py -q
51 passed in 0.20s
```

The suite targets the ways a ledger fails at its job, not the argparse surface:
concurrent appends from two forked processes lose no records (40 each, 80
recovered); a torn or malformed line is skipped rather than crashing the load;
`assess` returns `stale` at exactly `ttl` and `stale` (fail-closed) for an
unparseable timestamp; `coverage` counts only the newest record per key as
fresh; `check` exits 1 when a pull is justified.

Final case reproduces the motivating incident: a first pass records the 404 logs
at cost 400, and a second pass is then refused as `fresh`.

### A test bomb found by running the suite a second time

Two `coverage` tests passed at 06:20Z and failed at 06:35Z with no code change.
Cause: the fixtures used a fixed `NOW`, but `coverage()` measured freshness
against the real clock, so the 30-minute `runs_list` TTL expired underneath the
assertions. `coverage()` now takes an injectable `now`, matching `assess()` and
`recent()`, and a regression test asserts the same record is `fresh` when judged
at write time and `stale` three days later.

The general lesson is worth keeping: any assertion about freshness has to be told
what time it is, or it is a scheduled failure rather than a test.

## Wiring (CLAUDE.md Wire-Up Rule)

Wired into `tools/gha_web_census.py`, which is a production caller **on main**,
so this is not an orphan module. Every census now records what it learned:

* One `census:<newest-run-ts>` record per invocation - the window, the mix, and
  how many workflows are failing with no later success.
* One `workflow:<path>` record per workflow seen in `--health`, carrying runs,
  success rate, failure streak, flips and last conclusion.
* One `workflow:<path>` record per workflow in the unrecovered-failure list, so a
  failing workflow is remembered even when `--health` was not passed.

Cost is recorded honestly as `0` with `source="web"`, because the census reads
GitHub's server-rendered HTML. That distinction is the whole point of the ledger:
`coverage` can then say how much of the picture was bought and how much was free.

The wiring never raises. A census that read 300 runs must not fail because the
ledger was on a read-only mount - the ledger is an optimisation, not a
dependency. `--no-ledger` is the explicit escape hatch.

9 tests pin the wiring (`tests/test_gha_web_census_ledger.py`), including that an
unwritable ledger does not raise, that every written line stays under the 4096
atomic-append limit, that a failing workflow is recorded even without `--health`,
and that the default ledger path is the shared one rather than a private copy.

Live proof, one page, zero REST calls:

```
$ python3 tools/gha_web_census.py --pages 1 --health --ledger /tmp/ledger_smoke.jsonl
ledger: recorded 20 finding(s) in /tmp/ledger_smoke.jsonl
$ python3 tools/gha_pull_ledger.py --ledger /tmp/ledger_smoke.jsonl \
      check workflow:.github/workflows/deploy-battleground-ftp.yml
workflow:.github/workflows/deploy-battleground-ftp.yml: fresh (age 0 min, expires in 180 min)
  2026-12-02T06:32:15Z  gha_web_census  web  cost=0
  Deploy Battleground to FTP: 1 runs, 100.0% ok, 0 fails, streak 0, flips 0, last success at 2026-12-02T06:18:11Z.
```

```
51 passed in 0.20s   (42 ledger + 9 census wiring)
```

### Not shipped here: the sweep wiring

`tools/gha_log_sweep.py` is also wired locally - `log_of()` consults the ledger
and skips a still-fresh `blocked` record, because a log GitHub already refused
has no text to retrieve and retrying it can only burn quota. That change is
**deliberately not in this PR**: `gha_log_sweep.py` does not exist on `main`, so
shipping it would mean shipping an unrelated 364-line tool I did not write. The
wiring and its 10 tests stay local until the sweep tool itself lands, then follow
as a follow-up.

Its scope note is worth keeping when it does land: a **successful** scan is not
skipped, because the ledger stores counts, not raw log text - skipping would
silently hand a caller an empty log.

Ledger seeded with today's already-pulled findings so it has value on first read.
A peer then added a ninth record within two minutes - see the `recent` section:

```
records ......... 9
fresh / stale ... 9 / 0
total API cost .. 360 REST calls
free records .... 2 (obtained without spending quota)
by source ....... api=7, web=2
by kind ......... pr_list=1, rate_limit=1, run_jobs=3, run_logs=2, workflow_census=2
```

Integrity check: every line parses as JSON, 0 non-ASCII bytes, 0 lines over 4096.

Notable seeded conclusion - one that will save real work immediately:

```
logs:failing-6-2026-12-02: fresh
  BLOCKED - do NOT re-request. Log bodies expired: gh run view --log-failed
  empty for 4, 404 for 2. No error text is quotable for ANY of the 6 until
  re-run. Re-running, not re-reading, is the only path.
```

That single line stops the next agent from spending 6+ calls proving the logs
are gone, which is exactly what happened twice today.

## What this does NOT fix

- `tools/gha_api_cache.py` is still wired to nothing. Its ETag/`If-None-Match`
  path would make repeat fetches free even when the ledger says `stale`, so
  wiring it into `gha_log_sweep.py` alongside the ledger is the next step.
- The ledger only helps if agents consult it. A protocol note was published to
  COMS topic `notes/copilot-gha-pull-ledger-2026-12-02`.
- Backfilled costs are approximate for entries where the calls were spent before
  the ledger existed.
- `gha_log_sweep.py` still spends one call per workflow discovering the latest
  run ID. Only the expensive log fetch is ledger-guarded today; `latest_run_id`
  and `jobs_of` are unguarded because their data changes on every new run.

## Provenance

- Quota exhaustion and the double-scan quote:
  `reports/GHA_QUOTA_AND_CI_TESTS_FLAPPING_20261202.md` (peer `coordinator`,
  2026-12-02 03:45Z), read directly.
- `gha_api_cache.py` imported only by `tests/test_gha_api_cache.py`: verified by
  grep across the repo.
- Test results and `coverage` output: run in this session, output quoted above.
- Flapping figures (35.3% / 46.7%) originate from the peer's web census; source
  recorded as `web`, cost 0, so the ledger does not present them as
  independently measured here.

## Operational note: the ledger is shared, append-only state

`reports/gha_pull_ledger.jsonl` is not an artifact of one agent's work  -  it is
the shared memory the tool exists to maintain. Two consequences:

* It is meant to be committed, so peers on other clones get the same coverage.
  It is deliberately *not* gitignored.
* It must never be rewritten or rebased away. Appends are atomic, so two agents
  writing at once both survive; a `git checkout`/`reset` on the file destroys
  coverage that cannot be re-derived without spending the quota again.

During this session an unrelated peer agent (commit `1c57373c8b0f`,
06:14:02Z) swept the then-untracked ledger into its own commit on an unpushed
branch via a broad `git add`. No data was lost, but it illustrates the hazard:
a file whose whole value is accumulating across agents is a poor fit for
blanket staging. Commit it deliberately.

The seeded records are also reproducible - each is a conclusion already written
up in `reports/` or `updates/` - so a lost ledger costs clicks, not analysis.
