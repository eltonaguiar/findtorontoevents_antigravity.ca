# worldclass-intelligence: ten failing steps were invisible

**Date:** 2026-12-10

## What was broken

The workflow runs ten optional enrichment scripts. Each was invoked as:

```bash
if ! python3 X.py; then echo "::warning title=worldclass X::X.py failed -- optional enrichment, pipeline continues (see log)"; fi
```

So a failure produced one `::warning` line buried in a multi-thousand-line log, and the job
concluded **success**. Nothing at the job or run level said how many of the ten had failed.

Evidence that this is not theoretical — run 48482282645 (05:47Z, success) contains:

```
File "scripts/onchain_analytics.py", line 44, in store_onchain
    conn = connect_db()
_mysql_connector.MySQLInterfaceError: Access denied for user 'ejaguiar1_stocks'@'13.71.231.37'
```

and the run still read green. That particular script is placeholder scaffolding (`coins = [('ETH', '0x...')]`,
a bare `except: return {'whale_count': 0}`), so it was failing every run while looking optional.

## What changed

1. Each of the ten steps now **records its outcome** in `$RUNNER_TEMP/enrich.txt`
   (`ENRICH_OK <name>` / `ENRICH_FAIL <name>`) while keeping the same non-fatal behaviour.
2. A new final step, **Enrichment summary** (`if: always()`), prints
   `Enrichment: N ok, M failed (of N+M recorded)` and emits **one** aggregated warning naming
   the failures:

```
::warning title=worldclass enrichment::3 of 5 optional enrichment steps failed: onchain_analytics,options_flow,congress_tracker
```

Nothing became fatal: this is a visibility fix, not a gate change. A reader no longer has to
grep a huge log to learn that seven of ten enrichments died.

## Verification

- YAML parses; 20 `run:` blocks all pass `bash -n`; the 10 rewritten lines pass `bash -n`.
- Summary logic run against three synthetic outcome files:
  - 2 ok / 3 failed → counts correct, one warning listing all three names;
  - all ok → counts correct, **no** warning;
  - file absent → explicit "no enrichment step recorded an outcome" warning.

## Left alone deliberately

The onchain step still runs and still fails (DB unreachable from hosted runners, placeholder
address). It is now visible in the summary every run instead of silent. Making it fatal or
deleting it would change the pipeline's intent; surfacing it does not.
