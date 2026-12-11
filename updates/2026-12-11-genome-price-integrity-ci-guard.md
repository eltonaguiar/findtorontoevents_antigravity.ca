# 2026-12-11 — Genome price-integrity CI guard (and what the stash really was)

Follow-up to `2026-12-11-dsr-filter-fix.md` and `2026-12-11-mega-mutation-stale-price-fix.md`.
This note closes the three loose ends those left: the audit branch, `stash@{0}`, and the
missing prevention.

## 1. Branch merged

`audit/kimi-mega-mutation-2026-12-11` fast-forwarded into local `main`
(`e18be640da016` → `f47e4ab3865a3`, 2 commits, 9 files).

Re-verified from `main` after the merge, not before:

```
python3 -m pytest tests/test_mega_mutation_kline_order.py -q   -> 4 passed
python3 -m py_compile genome/mega_mutation_live_tracker.py \
    genome/mega_mutation_tournament.py \
    tools/genome_ledger_price_integrity.py                     -> ok
```

The branch was still needed: `git show main:genome/mega_mutation_live_tracker.py` had no
sort by open time and no staleness guard, i.e. nothing upstream had landed an equivalent fix
in the ~5 hours since the branch was written.

**Not pushed.** Local `main` only.

## 2. `stash@{0}` — 37 files that were never lost work

The stash was opened during the rebase to park changes made by *other* producers so the
rebase could proceed. Its 37 files turned out to be newer than main's copies
(`strategies_hub.json` 12:11Z vs 01:02Z, `registry_daily_ledger.json` 12:01Z vs 00:43Z), so
the obvious read was "the rebase dropped real work".

That read was wrong. The same files went dirty *again* during this session, and `ps`/`crontab`
explain it:

| Producer | Schedule |
|---|---|
| `tools/cron_explore_strategies.py` | `*/30` — rewrites `updates/strategy_exploration_2026-12-11.md`, `research/theory_lab/*.json`, `docs/strategy_hub/submissions/buffy_*.json` |
| `tools/strategy_frontier_loop.py --batch 6` | `*/20` — rewrites `reports/frontier/*` |
| `hub-serve-main-refresh.timer` | every ~10 min — rewrites `docs/strategy_hub/strategies*.json`, `panel_freshness.json` |

So the worktree is *continuously* dirty by design, and any stash of those files is a
20-minute-old snapshot of a regenerating artifact. This also resolves the earlier
unexplained "foreign generated files show as modified again" observation — it was these
cron jobs, not a git anomaly.

Action: `git stash show -p` archived to `/tmp/stash_archive_20261211/stash0.patch` (141 MB),
the live worktree diff to `worktree_20261211.diff` (140 MB), then the stash was dropped.
Both are recoverable; neither is worth committing, and committing them would publish a
snapshot the next cron tick overwrites.

`stash@{1}` (unrelated, `fix/gha-cache-artifacts-6509`) was left untouched.

## 3. The guard, and the false positive that had to be fixed first

`tools/genome_ledger_price_integrity.py` already produced the right table but always exited
0, so it could not gate anything. Added:

- `--fail-on-bad` → exit 2 when a ledger holds non-market prices.
- `--baseline` (default `tools/genome_price_integrity_baseline.json`) → the two historical
  defective ledgers are accepted with a written reason, so the job is not red-by-construction.
- exit 3 when it could not check anything — no ledgers found, or no bar could be fetched. A
  green run that never looked at a price is worse than a red one.
- `--out` so CI writes its report outside the tracked path.

### The false positive

First end-to-end run reported a *new* offender: `dna_winner_picks.json`, 56.2 % within 1 %.
It is not defective. Its root metadata says `"interval": "1h"` and all 48 prices are stamped
`09:34:06`; the tool compared them to the **4h** close of the containing bar (08:00–12:00),
so 1h30m of ordinary drift showed up as a 1.0–1.6 % "error".

Fixed by judging each ledger at its own interval, read from `metadata.interval`
(`INTERVAL_MS`, default 4h). Same ledger, same run, after the fix:

```
dna_winner_picks.json   1h   48 rows   100.0% within 1%   mad 0.60%   OK
closed_picks.json       4h 1405 rows     1.8% within 1%   mad 15.89%  off 99  STALE_99_BARS
```

The 99-bar signature is unchanged and still fires only on the two mega-mutation ledgers.
Had the guard shipped before this check, its first act would have been to fail on a ledger
that is correct — the exact way a guard gets deleted instead of trusted.

## 4. Verification

```
python3 -m pytest tests/test_genome_price_integrity.py \
                 tests/test_mega_mutation_kline_order.py -q      -> 12 passed
```

Exit paths, each executed:

| Case | Command | Exit |
|---|---|---|
| Baseline + real data | `--dir genome/data --fail-on-bad` | 0 (2 baselined, **0 new**) |
| New defective ledger | `--dir /tmp/pi_bad` (a copy of `closed_picks.json` as `new_ledger.json`) | 2 |
| Guard ran blind | `--dir /tmp/pi_empty --fail-on-bad` | 3 |

`tests/test_genome_price_integrity.py` (8 tests, offline) pins both mistakes this note
describes: the 1h-vs-4h interval inference, and the difference between a systematic 99-bar
majority and a single stray row.

## 5. Not done

- Historical rows in `closed_picks.json` / `mega_mutation_picks.json` are still unrepriced.
  That is deliberate: the signals were detected on reversed indicators, so correcting the
  price alone would attribute a real entry to a pick that was never actionable. The ledger
  stays as evidence of the bug, baselined, not laundered.
- `genome/data/tournament_results.json` still carries `survives_dsr` booleans from the old
  formula until `monthly-tournament.yml` next runs.

## 6. Landing it (2026-12-11 13:19 UTC)

The three commits (`b8e83d35bbd5f`, `9e00ac67ecf16`, `ce888c00a6f7a`) were rebased onto
`origin/main` and pushed. Local `main` had been 135 commits **behind** the bot traffic that
lands on this repo every few seconds, and the first push was rejected as non-fast-forward
mid-flight; a fetch/rebase/push loop landed it on the second attempt. The diff against
`origin/main` was exactly the 14 files of this work — no other author's changes rode along.

### First live run failed, and why that was the useful part

`48790982600` (workflow_dispatch, 2026-12-11 13:20 UTC) failed in 41s at **Offline guard
tests**, exit 2:

```
E   ModuleNotFoundError: No module named 'numpy'
guard: .github#34: Process completed with exit code 2.
```

Not a flaky test — a real gap that only a cold runner could expose. The test imports
`genome.mega_mutation_live_tracker`, and Python executes the parent package first:
`genome/__init__.py` → `from .dna_engine import ...` → `import numpy as np`. This machine has
numpy installed, so 12/12 passed locally and told me nothing. The workflow installed only
`pytest`, so pytest could not even collect the module.

Fixed by adding `numpy` to the install step, with the reason written at the install site so
the next person does not "tidy" it away. The sweep step itself never ran on that first
attempt, so its live behaviour was still unproven at the time of writing.
