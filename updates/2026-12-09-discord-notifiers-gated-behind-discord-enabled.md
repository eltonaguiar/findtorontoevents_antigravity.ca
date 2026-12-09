# Discord notifiers gated behind `DISCORD_ENABLED` (2026-12-09)

Owner rule applied: *"any discord related workflow can be disabled, except if any
financial prediction logic or non-discord stuff then it could stay, but the discord
part can go."*

## What was wrong

Seven workflows were already paused at the workflow level (`discord-bot`,
`discord-token-selftest`, `discord-heartbeat`, `discord_status`,
`clear-channel-command`, `send-accountability-reminders`, `closed-picks-command`),
but **68 steps in 47 other, active workflows still posted to Discord** — mostly
picks, status embeds and failure alerts. There was no single switch for the
posting itself, so turning Discord off meant either editing 31 files again or
leaving the posts running.

## What changed

Measured on `main` @ `4dc8c4b` (2026-12-09T03:52Z). Of the 68 Discord-touching
steps:

| bucket | steps | action |
|---|---|---|
| pure notifier (post only) | 36 | **gated** — `if: ${{ vars.DISCORD_ENABLED == 'true' }}` |
| producer (financial work in the same `run:`) | 25 | deferred, left running |
| not a Discord post at all (prose/Slack/`--no-discord`) | 7 | deferred, left alone |

31 workflow files touched, **36 insertions / 26 deletions**. No step was removed,
no `run:` body changed by a single byte, no `with:`/`env:`/`id:` changed.

Condition mapping keeps the original semantics:

* no condition -> `if: ${{ vars.DISCORD_ENABLED == 'true' }}`
* `failure()` -> `if: ${{ vars.DISCORD_ENABLED == 'true' && failure() }}`
* `always()`  -> `if: ${{ vars.DISCORD_ENABLED == 'true' && always() }}`
* anything else -> `if: ${{ vars.DISCORD_ENABLED == 'true' && (<original>) }}`

Steps whose `run:` also produces financial data (FreshPicks senders that persist
`freshpicks_sent.json`, all `git add/commit/push` steps, scanner engines that post
from inside Python, the trade executor, the genome promoter) were **not** gated:
suppressing those needs a script-level switch, not a workflow guard.

## How to resume posting

Set the repository variable `DISCORD_ENABLED=true`
(Settings -> Secrets and variables -> Actions -> Variables). Nothing else.
Deleting the variable, or setting it to any value other than `true`, keeps
posting off.

## Verification

* all 420 workflow files parse (`yaml.safe_load`);
* per edited file: step count, every `run:` body, `name`, `uses`, `with`, `env`,
  `id`, `continue-on-error` are byte-identical to `HEAD` — only the `if:` lines
  differ (checked against the `git show HEAD:` blobs, not against the patcher);
* `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py
  tests/test_schedule_guard_invariant.py -q` -> 59 passed;
* `actionlint` over the 31 edited files -> clean.
