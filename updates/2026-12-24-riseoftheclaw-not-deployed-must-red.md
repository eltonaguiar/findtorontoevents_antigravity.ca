# Rise of the Claw: total deploy failure now reds the run (partial stays green)

## What was broken

`.github/workflows/torontoevent-deploy-riseoftheclaw.yml` (cron `17,47 * * * *`)
deploys to two hosts. The `torontoevent.net` leg carries `continue-on-error: true`
(deliberate: one flaky host must not suppress the other's publish), which leaves
the "Verify deployment" step as the only place a failed FTP deploy can become a
red run.

That step judged the deploy by HTTP status codes alone. A 200 means the host is
serving *something* — while both FTP legs fail, it is serving the **previous**
run's files. So a run where neither host accepted this run's files printed
`primary_deployed=failure`, `mirror_deployed=failure`, one
`::warning title=mirror partially live::`, and concluded **SUCCESS**. The
primary stamp check could not catch it either: when the primary leg fails the
stamp is simply stale, but that check only ran after the dashboard probes.

Of 19 active scheduled workflows touching `torontoevent.net`, this was the only
one whose host leg was silent; every other either fails loudly or bounds itself.
Nothing in the estate opened or updated an issue on host failure.

## What changed

In the "Verify deployment" step only:

- Read the two step outcomes up front and raise a flag when **neither** leg is
  `success`:
  `::error title=riseoftheclaw not deployed::primary_deployed=… mirror_deployed=…`.
  An unset outcome is treated as a failure (fail-closed), so a skipped leg
  cannot buy a green run.
- Honour the flag with a final `exit 1` **after** every existing diagnostic
  line, so the log, the live-count summary, the stale-stamp check and the
  partial warning all still print on a red run.
- Exactly one live side keeps today's behaviour: green, with the byte-identical
  `::warning title=mirror partially live::mirror_deployed=${MIRROR_OUTCOME} mirror_live=$mirror_ok/5`.

Unchanged: cron, lftp/ftplib timeouts and retry counts, deploy payload, every
other printed line, `continue-on-error` on the mirror leg.

## Verification

- `python -m pytest tests/test_riseoftheclaw_not_deployed_red.py -q` → 5 passed.
  The step's own shell runs against stubbed `curl`/`sleep`/`python` that answer
  200 for every probe — i.e. the exact state that hid the dead deploy — across
  four cases: both dead (red + `::error`), mirror dead with its pages still 200
  (green, no error), mirror dead and answering 000 (green + unchanged partial
  warning), both live (green, silent).
- `actionlint -no-color -shellcheck= .github/workflows/torontoevent-deploy-riseoftheclaw.yml` → rc 0.
- `shellcheck -s bash` on the extracted step body → rc 0.
- `yaml.safe_load` of the workflow → 13 steps, parses.
- `python scripts/lint_workflow_masking.py` → 0 NEW silent workflows (13 baselined).
- Pre-existing tests over the workflow estate (`test_lint_workflow_masking`,
  `test_concurrency_queue_lint`, `test_action_pin_baseline`,
  `test_gha_quality_framework_q11`, `test_gha_skipped_latest_gate`) → 36 passed.
