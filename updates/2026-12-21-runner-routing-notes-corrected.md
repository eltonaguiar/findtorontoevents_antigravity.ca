# Runner-routing and DB-access notes corrected (2026-12-21)

Text-only correction. No workflow logic, trigger, step or `runs-on` value changes.

## Facts now true

1. Most jobs run on GitHub-hosted `ubuntu-latest`. The self-hosted `gx10` runners
   (three, Linux ARM64) are used for workflows that upload or probe over FTP and for
   three manual gx10 tests: `ops-db-egress-probe.yml`, `runner-smoke-test.yml`,
   `runner-smoke-test-linux.yml`.
2. GitHub-hosted jobs can log in to `mysql.50webs.com` (shown 2026-12-21 by
   `forward-observations-ingest.yml` run 50872187387 and by `mysql-trading-sync.yml`
   run 50886260174). The earlier note that hosted runners are refused with error 1045
   (issue #1917) no longer holds.

## Files and sentences changed

### `.github/workflows/ops-db-egress-probe.yml`

Header comment. Added a dated paragraph at the top of the comment (before the
`Issue #1917` paragraph, which is kept as history) stating fact 2 and that this probe
remains the gx10-side check. No step changed.

### `.github/workflows/ops-db-egress-probe-hosted.yml`

Header comment. Added the same dated correction after the first paragraph stating
fact 2, that no run of this probe has reached a login, and that the hosted login is
shown by the two runs named in fact 2. No step changed.

### `.github/workflows/ops-log-audit.yml`

| Before | After |
| --- | --- |
| `name: Ops - sharded audit of all workflows (self-hosted)` | `name: Ops - sharded audit of all workflows (GitHub-hosted)` |
| `Dispatch/schedule only, 3 shards on the gx10 pool.` | `Dispatch/schedule only, 3 shards on GitHub-hosted \`ubuntu-latest\`.` |

### `.github/workflows/alpha-quant-stack.yml`

`setup-python` step comment.

| Before | After |
| --- | --- |
| `# Cache disabled: this runs on the ARM64 self-hosted pool where a dozen` | `# Cache disabled: this ran on the ARM64 self-hosted pool where a dozen` |

The job's `runs-on` is a literal `ubuntu-latest`, so the present-tense sentence was false.

## Not changed (checked, still correct or owned by another PR)

- `feed-health.yml`: its `self-hosted` mention is a historical suggestion ("or use a
  self-hosted runner with latest payload"), not a claim about where it runs.
- `mysql-trading-sync.yml`: its comment already records the 2026-12-21 move to a hosted runner.
- `social-prediction-tracker.yml`: its `self-hosted` / `gx10-arm64` mentions describe the
  hang the step guards against, which was observed on gx10 and is what the `sudo -n`
  check is for.
- `gha-log-archive.yml`, `workflow-lint.yml`:
  skipped: owned by another PR (not edited here).
- `.github/actionlint.yaml` and the FTP workflows that still run on gx10: untouched.
