# Free-LLM fan-out review of three CI diagnoses

**Date:** 2026-12-01
**Method:** `tools/freellm_fanout.py`, driven off `~/freellm.txt` (86 keys, one per platform).
**Responded:** 2 of 10 callable providers — `mistral` (ministral-14b-latest) and `cohere`
(command-a-03-2025). The other eight failed on quota, not on the key: openrouter "key limit exceeded",
cerebras and huggingface 402 payment required, zhipu 429 "余额不足或无可用资源包", siliconflow 401 invalid
token, groq 403 error 1010 (Cloudflare block). Of the 86 keys, 76 have no endpoint in the driver.

**Read this as two independent opinions, not a vote.** Two is not a quorum, and I adjudicated each answer
against the code rather than counting.

## Verdict table

| Diagnosis | Mistral | Cohere | My adjudication |
|---|---|---|---|
| 1. Pages deploy | RIGHT | RIGHT | **RIGHT** — confirmed independently below |
| 2. CI NaN | RIGHT | RIGHT | **RIGHT** — with one caveat both raised |
| 3. Ingest secret | **WRONG** | **WRONG** | **They are wrong; my inference holds — but it was incomplete** |

## Diagnosis 1 — Pages deploy

Both said RIGHT and both said "but there may be other options". Mistral's mechanism is correct:
`build_type: legacy` explicitly disables artifact-based deployment, and `deploy-pages@v4` expects an
artifact. Cohere's "the fix might not be the only option" is fair — switching Pages to
`build_type: workflow` is the *other* option — but as I noted, that would likely break the four workflows
that deploy via `gh-pages`.

Nothing either said changes the conclusion.

## Diagnosis 2 — CI NaN

Both RIGHT. Mistral made a good distinction I had half-made: `[skip ci]` on the refresh commit is
*intentional*, not the bug; the bug is that the generator could emit invalid JSON at all. That is exactly
why the fix is at the writer and not at the CI check.

**Caveat both raised, and it is legitimate:** why were there NaN values in the payload in the first place?
My sanitiser converts them to `null`, which makes the file valid but does not answer why a feature value
was non-finite. That is a separate question and my fix does not address it. It stops the bleeding; it does
not explain the wound.

## Diagnosis 3 — the ingest secret: both models are wrong, but they forced a better answer

Both said WRONG. Their reasoning:

> "A step with a false `if:` condition can still report failure… the guard could pass if the secret is an
> empty but non-empty string."

That is confused. GitHub Actions marks a step whose `if:` evaluates false as **`skipped`**, never
`failure`. An empty secret makes `env.DB_PASS_STOCKS != ''` false → skipped. The observed conclusion was
`failure`, so the guard evaluated true, so the variable was non-empty. The inference stands.

**But they were right to push, because my conclusion was incomplete.** "Secret is configured" is not
"ingest can work", and I presented it as if it settled the matter. The decisive check:

```python
# alpha_engine/forward_observations_ingest.py:357
from tools.db_env import get_stocks_creds
conn = pymysql.connect(**{k: v for k, v in get_stocks_creds().items() if k in keep})
```

The ingest connects to **`ejaguiar1_stocks`**. And per the `db-schema` skill:

> `ejaguiar1_stocks` is **only connectable from the 50webs server IP** — external connections (dev
> machine, CI) get `Access denied`.

**So the workflow cannot work as designed.** A GitHub runner has the credential and is refused by host
policy. It ingests nothing, the ledger does not grow, and the watchdog correctly reports non-accrual.

That is the same root cause as the stale `backtests` table: **both pipelines depend on a database that
refuses connections from CI.** One was never scheduled; the other is scheduled and cannot connect. They
present as two unrelated failures and are one problem.

I verified the credential itself is fine by connecting from this desktop: `SELECT MAX(id) FROM
bt_backtest_trades` returned 32,724,171. The password works. The network path does not.

## What this exercise demonstrated

Useful: two models flagged the weakest of my three claims, and chasing their (wrong) objection found the
real answer — the DB is unreachable from CI. Adversarial review does not have to be correct to be
valuable; it has to be specific enough to force a check.

Not useful: the eight providers that failed on quota. Ten configured endpoints produced two working
opinions, and both were the same two models that worked an hour ago. The key file is much wider than it is
deep.

## Reproduce

```bash
python3 tools/freellm_fanout.py --list
python3 tools/freellm_fanout.py --prompt-file <prompt.txt> --out-dir /tmp/out
```

Every model name in the driver was re-verified on 2026-12-01 against each provider's live `/models`
endpoint. The original hardcoded lists were 100% stale — all ten 404'd.
