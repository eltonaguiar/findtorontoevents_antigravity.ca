# GHACTIONS index rebuild + peer review (2026-12-09)

## Part 1 — the "six stale RED labels" premise was wrong

The request was to rebuild `INDEX.json` so six labels (`meta-strategy`,
`money-ready-snapshot`, `ml-battleground-retrain`, `workflow-lint`,
`gha-quality-framework`, `strategy-exploration`) stopped reading RED.

Measured, in the **canonical** tracker
(`.../GHACTIONS/eltonaguiar/findtorontoevents_antigravity.ca`):

| artifact | verdict counts |
|---|---|
| `WORKFLOWS/*/meta.json` (source of truth) | 420 GREEN, 8 RED, 7 COST_DEFECT, 4 BY_DESIGN, 2 SKIPPED, 1 SILENT_FAILURE |
| `INDEX.json` (derived) | **identical** |
| `INDEX.md` (derived) | **identical** |

All six already read `GREEN_VERIFIED` (or `COST_DEFECT` for `strategy-exploration`)
in both the source and the derived index. My earlier "six stale RED labels" claim
came from a **stale copy** of the index, not from the tracker. There was nothing to
repair for those six; the premise is retracted.

The genuinely RED set at rebuild time was:

```
audit-dashboard            genome-daily-pipeline      regime-terminal
ci-tests                   protected-path-guard       db-password-leak-guard
torontoevent-deploy-live-monitor                      clear-channel-command
```

## Part 2 — the tool

`tools/gha_index_rebuild.py` regenerates `INDEX.json` + `INDEX.md` from
`WORKFLOWS/*/meta.json` and can optionally re-verify non-green workflows against the
live API. It is deliberately conservative, because the tracker's own `DESIGN.md` §4
says:

> Never claim `GREEN_VERIFIED` from a run conclusion alone.

Guards it enforces, each added after the tool did the wrong thing in a dry run:

| observed misbehaviour | guard |
|---|---|
| `_schedule-fields` / `gha-scan-job` → `NEVER_RAN` | `workflow_call`-only workflows stay `BY_DESIGN` |
| `alpha-engine-bond` → `NEVER_RAN` | `.disabled` files keep their prior verdict |
| `ci-tests` → `GREEN_VERIFIED` off one lucky successful run | promotion requires every completed run in the window to be clean, not just the latest |
| `db-password-leak-guard` → no runs (it has 590) | branch scope applies only to `schedule` workflows; push guards are queried across branches |
| "Fetch base + head **commits**", "Checkout (shallow … 371k **commits**)" counted as work | read-plumbing (`checkout|fetch|setup|install|cache|download`) is excluded before matching |
| `backup-verify` (monthly) → `STALE` at 313h, `cftc-cot-refresh` (weekly) → `STALE` at 93h | day-of-month / day-of-week fields are read before assuming a daily cadence |
| 31 workflows had their `verdict_note` overwritten with "run-list query failed" | an unanswered query writes **nothing** (this one happened for real during a rate-limit window and was restored from backup) |
| `COST_DEFECT` / `BY_DESIGN` overwritten with GREEN | those two verdicts are sticky; the live result is appended to the note instead |
| `SILENT_FAILURE` asserted from an absence of evidence | no downgrade to SILENT_FAILURE without log evidence (§4 requires a log line) |

## Part 3 — what the rebuild changed

Dry-run before writing proposed four promotions, each with a named side-effect step:

| workflow | from | to | evidence |
|---|---|---|---|
| `db-freshness-guardian` | SILENT_FAILURE | GREEN_VERIFIED | run 48279315468 success; step "Upload freshness report" |
| `db-password-leak-guard` | RED | GREEN_VERIFIED | run 48278173229 success; step "Diff against base + grep added lines" |
| `genome-daily-pipeline` | RED | GREEN_VERIFIED | run 48269324991 success; step "Upload data artifact" |
| `live_tracker` | SKIPPED | GREEN_VERIFIED | run 48271780269 success; step "Sync live picks" |

Everything else was either a no-op or was refused by a guard above. In particular:

- `audit-dashboard` and `ci-tests` stay RED — their newest run had no terminal
  conclusion when checked, and neither has a clean window.
- `clear-channel-command` stays RED — latest succeeded but 2 of the last 5 failed.
- `torontoevent-deploy-live-monitor` stays RED — run 48266327942 failed.

## Part 4 — peer review (local models; cloud unavailable)

The request asked for a multi-model second opinion. What was actually reachable on
this host:

| provider | status |
|---|---|
| `qwen3-coder:30b-top6` (local Ollama) | **ran** |
| `qwen3:4b-instruct-2507` (local Ollama) | **ran** |
| `gpt-oss:20b` (local Ollama) | responded empty — reasoning budget consumed, no answer |
| `grok` CLI | 401 unauthorized |
| `gemini` CLI | `IneligibleTierError` — client no longer supported |
| `codex` CLI | exits 2, needs a `--profile` value |
| `opencode`, `kilo` | interactive TUIs, time out headless |
| `apinex`, `subq`, `mercury-3` | **no such binaries on this host** |

`qwen3-coder:30b` verdict: both cron fixes correct; the cadence/threshold change is
acceptable; no defect found in the tool logic it was shown.

`qwen3:4b` raised four points, which I checked rather than accepted:

1. *"the original cron remains in the workflow"* — **false**, measured: `grep` shows
   only `34 */3` in `meme-scanner.yml`. The model was reading the removed `-` line
   of the diff as if it were still present.
2. *"gating and cron string must match"* — true, and already done in the same commit.
3. *"5h max-age at 4h cadence may not preserve missed-deploy detection"* — worth
   checking. Arithmetic: a failed deploy leaves the previous payload live at
   ≈ 4h interval + ≈ 1.8h runtime ≈ 5.8h > 5h, so it still fails. The margin is thin
   for unusually fast runs, **but** the gate also asserts the live payload is newer
   than the payload this run built (`--expect-newer-than`), which fails a missed
   deploy independently of the age threshold. Detection does not depend on the 5h
   number alone.
4. *"`SIDE_EFFECT_RE` matches 'checkout'/'setup'"* — true of the regex alone; the
   exclusion list that runs first handles it. The model saw only the first 120 lines
   of the tool and so never reached the filter.
