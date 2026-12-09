# Owner actions (things repo/CI cannot do)

Grants and console/user-interface changes that must be made by a human outside this
repository. Each entry names the evidence and the command that verifies the fix.

## 1. Discord — grant the bot MANAGE_MESSAGES on #freshpicks

- **Workflow:** `.github/workflows/clear-channel-command.yml` (workflow_dispatch only, no cron)
- **Symptom:** `clear-channel-command: nothing was deleted - the bot most likely lacks
  MANAGE_MESSAGES in this channel`, exit 1.
- **Evidence:** run `45875893722` (2026-11-26) bulk-delete 403 (0/100 deleted) on channel
  `#freshpicks` `1476311595977150779`; run `48072975550` (2026-12-08T13:41Z) failed the same way.
- **Measured 2026-12-08 (run `48174718291`, read-only probe):**
  `PROBE_STATUS=ok`, `PROBE_SOURCE=computed`, `PROBE_BITMASK=2248473465839169`,
  `PERM_MANAGE_MESSAGES=false`. The bot's computed permissions on that channel genuinely
  exclude `MANAGE_MESSAGES` (0x2000); it can view/read history but not moderate.
- **Fix (server owner, Discord UI):** channel `#freshpicks` → Edit Channel → Permissions →
  bot's role → **Manage Messages** → Save. Repo/CI cannot grant Discord permissions.
- **Verify:** `gh workflow run clear-channel-command.yml -f channel=freshpicks -f dry_run=true`
  → the preflight must print `PERM_MANAGE_MESSAGES=true`. Then dispatch with `dry_run=false`
  (optionally `limit=1`) to clear for real.

### How the workflow behaves until the grant lands

The destructive step is gated on a read-only preflight
(`python signal_aggregator/clear_channel_command.py --probe-permissions <channel>`,
which asks Discord for the bot's computed channel permissions):

| probe result | behaviour |
| --- | --- |
| `MANAGE_MESSAGES=true` (or undeterminable) | delete, and fail honestly on any real API error |
| `MANAGE_MESSAGES=false` | skip deletions, finish **green** with `::warning title=OWNER_ACTION_REQUIRED` and a step summary naming the grant |
| probe itself broken (token/webhook/API) | **red**, so a tooling failure is never laundered as an owner action |

Rationale: a permanent red that only the server owner can clear is noise for the GHA
digests, not signal. The green-with-warning state is explicit and machine-readable
(`OWNER_ACTION_REQUIRED`), and the preflight turns red again the moment the probe can no
longer tell us the truth.
