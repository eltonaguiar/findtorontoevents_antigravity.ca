# Structurally dead GitHub Actions gates — 2026-12-02

A skipped step reports **skipped**, not **failed**. Every gate that can never be true is
therefore invisible to run statistics: the workflow stays 100% green while the step it guards
never executes. This is the "silent success" class behind several of the 50–52
"green-but-recently-red" workflows in the 411-workflow pass.

## Tool

`tools/gha_dead_gate_scan.py` — scans workflow YAML directly and reports:

| class | meaning |
|---|---|
| `missing_input` | `inputs.X` gate where X is not declared in `workflow_dispatch.inputs` or `workflow_call.inputs` |
| `dispatch_only` | `inputs.X` gate in a workflow with neither dispatch trigger |
| `missing_step` | `steps.<id>.outputs.<name>` where step `<id>` is absent, or never writes `<name>` |
| `missing_schedule` | `contains(github.event.schedule, '<cron>')` with no matching cron entry |
| `schedule_never_matches` | same, but a `workflow_dispatch` fallback keeps the step reachable — the *scheduled* path is gone |
| `UNREADABLE` | YAML failed to parse (reported, never guessed) |

Tests: `tools/tests/test_gha_dead_gate_scan.py` — **12 passed**.

## Result: 392 workflows scanned, 3 findings — all one workflow

### `signal-recorder.yml` — the scheduled path cannot fire (3 steps)

```yaml
on:
  schedule:
    - cron: '33 * * * *'      # line 5
...
if: contains(github.event.schedule, '3 4') || github.event_name == 'workflow_dispatch'   # lines 52, 56, 60
```

`contains('33 * * * *', '3 4')` is false, so the three guarded steps run **only on manual
dispatch**. The intent was presumably a 03:04 daily cron that was later changed to hourly while
the gate was left behind. Nothing fails, nothing goes red — the recorder simply never records on
schedule, and no run statistic can show it.

**Fix (needs an owner — `.github/workflows/` is not this agent's path):**
replace `contains(github.event.schedule, '3 4')` with `github.event_name == 'schedule'` if it
should run every hour, or add the `3 4 * * *` cron entry if it really is meant to be daily.

## False positives found and fixed before reporting

The scanner's first run reported **180** `missing_step` findings and its second reported **4**.
Neither number was publishable. The failures are recorded because each one is the easy way to
lose trust in a scanner that is supposed to catch silent failures:

1. **Escaped quotes** — outputs were matched against `json.dumps(step)`, where
   `echo "mode=value"` appears as `echo \"mode=value\"`. Every step looked silent.
2. **Writer idioms** — 68 findings were `id: mode` steps writing
   `echo "mode=${{ inputs.mode }}" >> $GITHUB_OUTPUT`; another batch wrote outputs from python
   (`f.write(f"needs_training=...")`). The matcher now covers `echo`, `printf` and `.write`.
3. **`workflow_call` inputs** — `inputs.X` is legitimate under `workflow_call`; the check now
   unions both dispatch triggers.
4. **Reachable-but-scheduled gates** — a gate with a `workflow_dispatch` fallback is not dead,
   so it is reported as `schedule_never_matches`, not `missing_schedule`.
5. **Single-quoted outputs** — `echo 'has_db=false' >> $GITHUB_OUTPUT`
   (`simulation-picks-resolver.yml:26`) was missed by a matcher that only allowed `"`. That step
   writes its output on both branches and its gate is healthy.

180 → 4 → 3, and the remaining 3 were read in the source before being written down. Each of the
five false-positive classes now has a test, so a future edit cannot quietly reintroduce one.

## Caveats

- `vars.*` gates are **not** judged: repo variables live in repository settings, not the repo,
  so claiming one is unset would be a guess. They are absent from the findings, not cleared.
- A gate can be reachable and still wrong (e.g. requiring an output only set on one branch of a
  script). This tool checks structure, not semantics.
- 392 of 412 files parsed; the rest are `.disabled`/non-YAML entries.

## Reproduce

```bash
python3 tools/gha_dead_gate_scan.py --json /tmp/dead_gates.json
python3 -m pytest tools/tests/test_gha_dead_gate_scan.py -q
```
