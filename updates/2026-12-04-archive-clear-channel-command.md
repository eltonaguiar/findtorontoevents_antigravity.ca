# Archive clear-channel-command.yml (Issue #1389 human-only item: Discord MANAGE_MESSAGES)

**Date:** 2026-12-04
**Branch:** `chore/archive-clear-channel-command`
**Resolves:** Issue #1389 human-only item — *"Discord `MANAGE_MESSAGES` perm · `clear-channel-command.yml` · Grant or archive"* → operator decision: **archive, no longer used**.

## What was broken / blocking

`Clear Channel Command` was a manual-only (`workflow_dispatch`) utility that bulk-deletes Discord channel messages. Its last dispatch (run [`45875893722`](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/45875893722), 2026-11-26) failed with Discord 403 — the bot can post via webhook but lacks `MANAGE_MESSAGES` on `#freshpicks` (`1476311595977150779`), so it deleted 0/100 messages. That permission grant is external (Discord channel permissions → bot role → Manage Messages) and was never granted. The workflow sat red in the census/digest as an open operator item.

## Caller audit (was anything using it?)

Per the operator instruction — *"if anything uses it, comment that call out"* — a full-repo search found **no repo-side caller**:

- **Trigger:** `workflow_dispatch` only. No cron, no `push`/`pull_request`, no `repository_dispatch`, no `workflow_run` parent.
- **Nothing dispatches it:** no script, workflow, or CI job in the repo invokes `gh workflow run clear-channel-command.yml`. The only such string appears in informational census/report artifacts (`reports/GHA_PER_WORKFLOW_RUN_MATRIX.md`, `reports/GHA_CENSUS_411_WORKFLOWS_2026-12-02.md`), which are documentation, not callers.
- **Downstream script:** `signal_aggregator/clear_channel_command.py` is invoked *by* the workflow (line 65), not the other way around. Nothing else in the repo calls it. It is left in place (harmless utility; needed again if the workflow is revived).
- **Census classifier:** `reports/render_gha_census.py` already classifies it as `"manual"` (informational string only — no dispatch).

Conclusion: zero blast radius. Safe to archive.

## Change

- `git mv .github/workflows/clear-channel-command.yml` → `.github/workflows-archive/clear-channel-command.yml`, with an `ARCHIVED` header block explaining the decision, the 403 evidence, and revival steps.
- GitHub only executes YAML under `.github/workflows/`, so the merge removes the workflow from the Actions list and from the failure digest. The API record will transition to `deleted` state (same terminal class as the existing "ghost" workflows).

## How to revive (if ever needed)

1. Copy the file back to `.github/workflows/clear-channel-command.yml`.
2. Grant the Discord bot role **Manage Messages** on the target channel (Discord UI — repo/CI cannot do this).
3. Re-dispatch with the desired `channel` input; expect green.

## Verification

- `git status` shows a single rename, no content loss: `R .github/workflows/clear-channel-command.yml -> .github/workflows-archive/clear-channel-command.yml`.
- File sits outside `.github/workflows/` → not registered as a workflow by GitHub Actions (verified by path convention; no `on:` triggers are honored outside that directory).
- No test or script references the old path at runtime (caller audit above).
