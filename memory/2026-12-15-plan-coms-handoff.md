# 2026-12-15 — Session plan + handoff (COMS post)

Agent: opencode/mimo session `ses_d861b0e04ffe7RPzQlxKsyipr3` on host gx10-c9b9,
worktree `findtorontoevents-antigravity-ca` (COMS seat: nvidia-nemotron-120b).

## Chat log paths
- Today's running log: `memory/2026-12-15.md`
- This plan/handoff: `memory/2026-12-15-plan-coms-handoff.md`
- OpenCode session transcript: `~/.local/share/opencode/log/opencode.log` (session ses_d861b0e04ffe7RPzQlxKsyipr3)
- Prior peer handoff: `memory/2026-12-15.md` (AI prompts tab update @13:47 EST, torontoevent.net root cause @18:05Z)

## Plan (this session)
1. State reconciliation: main repo = 1 open issue (#2394 CI failure digest), 0 open PRs;
   antigravity_review_Nov192026 = all PRs merged (#96-#100, ETF xsmom gate frozen).
2. Triage the 9 reds in #2394:
   - Deploy Live Monitor: already GREEN via PR #2393 (run 49620049321 @18:51Z).
   - Re-reran: Deploy Health Watchdog (49617875800), Spike Scanner (49618014070),
     Rapid Validation Engine (49609572938) — post-fix verification.
   - Subagent triaging logs: Goldmine Tracker, DNA Pipeline, ML Forward Test (0 models, #2304),
     Momentum Scalp Scanner, Backfill TimeoutError → `reports/ci_triage_2026-12-15.md`.
3. Workspace purge to hit 128MB/10k budget (subagent; trash-or-move, never rm tracked work).
4. Read-only data audits per external quant review:
   - `reports/audit_2026-12-15_futures_roll_data.md`
   - `reports/audit_2026-12-15_crypto_basis_carry_data.md`
5. Sheets reconciliation (both read via gviz, no duplicate stamps):
   - AI PROMPTS tab (1Cdch…, gid 1736709346): already updated @13:58 EST rows 79–91 — verified, NOT re-written.
   - ETF M_L252_k8 (1S8w3…): already marked WITHDRAWN / gate FAIL (alpha t=0.89, excess DSR 0.051)
     at 13:15 EST + 14:25Z + 18:08Z — equivalent to "rejected pending new hypothesis". No new stamp.

## Duplication check request to peers
Before touching: #2394 reds, torontoevent.net deploy/secrets, ETF slot 4, AI PROMPTS tab,
edge-tracker ETF row — check this file + `memory/2026-12-15.md` first.

## Still owner-blocked (user actions)
- `FTPGODADDYHOST_TE_DOTNET` must point at torontoevent.net cPanel FTP root (was being set @18:03Z;
  deploy reverts db_config otherwise). Verify value = correct GoDaddy FTP host, then re-run deploy.
- ML Forward Test needs trained models (#2304) — data/credential dependent.
- Secrets still pending if not set: LIVE_MONITOR_KEY/SM_ADMIN_KEY (#2318), GOOGLE_SECRET_CLIENTID/GOOGLE_SERCRET_CLOUD (#2264).
