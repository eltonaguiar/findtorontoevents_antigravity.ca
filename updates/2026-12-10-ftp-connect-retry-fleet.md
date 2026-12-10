# FTP deploys that retry survive; the ones that do not, fail

**Date:** 2026-12-10

## Evidence

At 07:14Z `deploy-friendtracker` failed at `Deploy to torontoevent.net (GoDaddy)` with
`TimeoutError: timed out` raised inside `socket.create_connection` — the TCP connect never completed.
That run already carried the `timeout=30` from #1924, so the bound worked (fail fast instead of hanging),
but the deploy still died on the first attempt.

The decisive comparison:

| workflow | host secret | retry | last runs |
|---|---|---|---|
| deploy-battleground-ftp | `FTPGODADDYHOST_TE_DOTNET` | **yes** (3 attempts) | 7 success / 1 failure |
| deploy-friendtracker | `FTPGODADDYHOST_TE_DOTNET` | **no** | 3 failures in a row (12-09 08:58 → 12-10 07:14) |

Same secret, same host, minutes apart — and probing `torontoevent.net:21`, `tdotevent.ca:21` and
`findtorontoevents.ca:21` from outside returns a Pure-FTPd banner in 0.03–0.15 s. The host is up. What
separates the two workflows is retry.

## Change

Added a 3-attempt connect retry (40 s max per attempt, 10 s backoff, `raise` on the last attempt) to
every FTP deploy that still lacked it — **21 connect sites across 9 workflows**:

backtest-and-deploy (2) · claudes-test-portfolios (1) · deploy-fc-api-hotfix (2) · deploy-fc-frontend (2) ·
deploy-friendtracker (4) · deploy-fte-index (1) · deploy-movieshows3-hotfix (2) · fix-ghost-cards (6) ·
send-accountability-reminders (1)

Workflows that already had retry (battleground, incubator, deploy-alpha-dashboard,
deploy-findcryptopairs-ftp, riseoftheclaw-deploy) were left untouched. `import time` is inserted at each
retry block, so no `NameError` regardless of how that heredoc imports.

## Verification

- 9/9 files parse as YAML
- Every embedded Python body compiles: **16 heredocs + 8 `python3 -c` bodies**
- The real `deploy-friendtracker` heredoc executed against a stubbed `ftplib`:

```
[temporarily failing host]
connect attempt 1/3 failed: timed out
connect attempt 2/3 failed: timed out
RESULT: completed after 3 connect attempts

[host down for the whole window]
connect attempt 3/3 failed: timed out
RESULT: raised TimeoutError after 3 attempts
```

The last case still fails the job — retry buys tolerance for a stall, it does not mask an outage.
