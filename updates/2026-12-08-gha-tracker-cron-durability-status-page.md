# GHA tracker: cron-durable peer merge, status page, and the cross-aggregator missing input

Date: 2026-12-08
Owner: buffy

## 1. The peer-snapshot watcher now survives reboots

**What was broken.** `tools/gha_tracker_peer_merge.py --watch` was started as a
session-bound background process (PID 3008988). It worked, but it lived in this
session's process tree: a reboot, a reaped shell, or a closed session killed it
silently and peer snapshots would pile up in `reports/gha_tracker/share/`
unmerged, with no COMS report.

**What changed.** Added one crontab line (no code change needed — `--once` already
merges the first unmerged snapshot and exits, and the merge is idempotent via the
SHA-256 state file):

```
*/5 * * * * cd /home/eaguiar2015/gha_tracker_watch && /usr/bin/flock -n /tmp/gha_peer_merge.lock /usr/bin/python3 tools/gha_tracker_peer_merge.py --once --db /home/eaguiar2015/findtorontoevents_antigravity.ca/reports/gha_tracker/gha_job_tracker.sqlite3 --share /home/eaguiar2015/findtorontoevents_antigravity.ca/reports/gha_tracker/share --state /home/eaguiar2015/findtorontoevents_antigravity.ca/reports/gha_tracker/.peer_merge_state.json >> /home/eaguiar2015/gha_tracker_watch/watcher.log 2>&1
```

- `flock -n` prevents two merges racing over the single-writer DB.
- The state file stays outside `share/`, so it cannot be mistaken for a snapshot.
- The session-bound `--watch` process was stopped; cron is now the only mechanism.
- Cron runs from the stable worktree `/home/eaguiar2015/gha_tracker_watch`
  (detached `origin/main`) because the main checkout does not carry the merged
  `tools/gha_tracker_peer_merge.py`.

**Verified (evidence, not the crontab's existence).**
- `crontab -l` shows the line; `systemctl is-enabled cron` = `enabled`,
  `is-active` = `active`.
- The exact cron command was executed by hand: rc=0, log line
  `no unmerged peer snapshot in …/share` appended to `watcher.log`.
- Full merge cycle on a **copy** of the live DB (so no synthetic row pollutes the
  real index), with a synthetic peer snapshot dropped in a temp `share/`:

```
DELTA APPLIED (rows):
  runs        1827 ->   1828   (+1)
  run_jobs    2063 ->   2064   (+1)
  findings     314 ->    315   (+1)
CROSS-COMPARE: runs only in snapshot 1, jobs 1, finding keys 1 (missing_file)
CONCLUSION CONFLICTS: none
```

  Second pass over the same directory: `no unmerged peer snapshot` — the SHA-256
  state file made it a no-op, which is the property that stops duplicate merges.

## 2. Cross-aggregator `missing_file`: which input is absent, and why

`cross-aggregator.yml` produced 21 of the 46 `missing_file` findings, always in
runs that concluded **success**. The absent inputs are not one file — the loader
in `cross_aggregation/aggregator.py` maps **42** system inputs, and **20 of them
do not exist in any checkout**:

```
mercury2/data/active_picks.json
battleground/data/active_picks.json
ml_battleground/system_a_filter/data/active_picks.json
ml_battleground/system_b_regime/data/active_picks.json
ml_battleground/system_c_deeplearn/data/active_picks.json
ml_battleground/system_d_carry/data/active_picks.json
ml_battleground/system_e_momentum/data/active_picks.json
ml_battleground/system_f_clawsofdoom/data/active_picks.json
breakout_arena/approach_a_sr_breakout/data/active_picks.json
breakout_arena/approach_b_ml_breakout/data/active_picks.json
breakout_arena/approach_c_spike_reverse/data/active_picks.json
ml_battleground/ensemble_data/agreement_alpha_picks.json
ml_crypto_predictor/enhanced_models/live_picks/active_picks.json
claude_gainer_ml/tracker/claude_live_picks.json
claude_gainer_ml/tracker/short_term_active.json
paper_trading/data/active_picks.json
coinglass_strategies/data/active_picks.json
battleground/data/incubator_signals.json
battleground/data/chatgpt_combined_signals.json
smart_money/data/active_picks.json
```

**Root cause (traced, not inferred).**
1. `.gitignore:326` is `**/data/active_picks.json`.
2. Commit `94c208b8d43ed` (2026-05-25, "chore: gitignore v6 … live-state JSONs")
   removed those files from tracking. `git ls-tree -r HEAD` confirms they are
   absent, and they do not exist on disk locally either.
3. They are *produced* by sibling workflows/jobs (`battleground/export_top_picks.py`,
   `signal_aggregator/*`, `ml_crypto_predictor`, …), so a fresh Actions checkout
   starts with none of them.
4. `_load_json()` (aggregator.py:445) catches every exception, prints
   `[WARN] Could not load <path>: [Errno 2] …` and returns `[]`. The run continues
   and concludes `success`.

**Scale, from a real run.** Run `48018722484` (2026-12-08T08:21Z) logged **19**
`Could not load` lines in a single job — the 20 paths above minus one, plus
`alpha_engine`-relative variants. The DB holds only **3** findings for that run
because `MAX_LINE_SAMPLES = 3` in `tools/gha_job_tracker.py:118` caps stored
evidence lines per `(job, category)`. So the tracker's `missing_file` count is a
*sample*, not the input count.

**Not the same class as a repo defect.** The aggregator degrades to a smaller
ensemble rather than failing; the consensus count it publishes is computed over
whichever systems happened to have state in that runner. That is a correctness
caveat for the consumer of `data/aggregated_picks.json`, not a broken workflow.

## 3. Status page

`tools/gha_tracker_status_html.py` renders the tracker DB to one self-contained
HTML page (`read-only` SQLite handle, no network, no dependencies):
totals, findings by category (with the upstream categories marked), the
"inputs absent at scan time" table above, and the latest run per workflow.
Output: `reports/gha_tracker/status.html`.

Regenerate with:

```bash
python3 tools/gha_tracker_status_html.py \
  --db reports/gha_tracker/gha_job_tracker.sqlite3 \
  --out reports/gha_tracker/status.html
```

## 4. Verification

- `python3 -m pytest -p no:debugging tests/test_gha_tracker_status_html.py -q`
  → **4 passed** (latest-run selection, totals, category caveat, path parsing
  from both the loader warning and a raw `FileNotFoundError`).
- Full merge cycle and idempotence: output quoted in section 1.
- Tracker refresh after this work: **420 workflows / 2,192 runs / 2,495 jobs
  (2,302 with log text) / 363 findings**, 2,071 API calls,
  masked step failures **0**.

Paper only. Tracker data; no trading decision depends on this page or the merge.
