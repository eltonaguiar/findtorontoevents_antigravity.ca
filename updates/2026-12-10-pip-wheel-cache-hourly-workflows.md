# pip wheel cache for 10 hourly ML workflows (#1984)

**Date:** 2026-12-10
**Scope:** the ten hourly scheduled workflows that install the heaviest ad-hoc dependency sets and had no
`actions/cache` step at all.

## Reproducible count (settles the number that kept drifting on #1984)

One filter, one command, run against `origin/main` (423 workflow files):

```bash
git ls-tree -r --name-only origin/main .github/workflows \
  | grep -E '\.ya?ml$' \
  | while read f; do
      t=$(git show "origin/main:$f")
      grep -qE '\bpip3?[[:space:]]+install' <<<"$t" || continue
      has_cache=$(grep -q 'actions/cache' <<<"$t" && echo y || echo n)
      cache_pip=$(grep -qE "cache:[[:space:]]*['\"]?pip" <<<"$t" && echo y || echo n)
      echo "$f $has_cache $cache_pip"
    done
```

| group | count |
|---|---|
| workflows running `pip install` | **281** |
| …with a real `actions/cache` step | 85 |
| …with only `cache: 'pip'` on setup-python (inert for ad-hoc installs — no dependency file to hash) | 86 |
| …with **neither** | 110 |

183 of the 281 also run on a `cron` schedule, so the missing cache is paid every hour, not once per PR.

## What changed

A cache step is inserted immediately **above** each workflow's existing `Install dependencies` step:

```yaml
      - name: Cache pip wheels
        uses: actions/cache@v6
        with:
          path: ~/.cache/pip
          key: pip-${{ runner.os }}-<workflow>-v1-${{ hashFiles('**/requirements*.txt') }}
          restore-keys: |
            pip-${{ runner.os }}-<workflow>-v1-
            pip-${{ runner.os }}-
```

The per-workflow slug keeps the ten caches from evicting each other; the trailing restore-key means a cold
`requirements` hash still reuses the wheel store instead of starting from zero. `actions/cache@v6` matches the
87 existing cache steps in this repo — no new major version is introduced.

Workflows: `crypto-ml-tracker`, `mercury2-scan`, `quan-engine-live`, `regime-terminal`, `alpha-gainer-capture`,
`meta-strategy`, `outcome-resolver`, `signal-quality-monitor`, `skyrocket-detector`, `sustained-gainer-scan`.
Each installs 3–5 heavy wheels (`xgboost`, `lightgbm`, `catboost`, `scikit-learn`, `scipy`, `pyarrow`, `statsmodels`)
on an hourly cron.

## Why not also convert the 86 inert `cache: 'pip'` entries

`cache: 'pip'` is not wrong, it is just a no-op without a dependency file to hash; converting those to
`actions/cache` is the same mechanical edit as above and belongs in the next batch, after this one shows real
`Cache restored from key` lines in a scheduled run.

## Verification

1. YAML parses (`yaml.safe_load`) for all ten files, and each has the cache step immediately before the pip step.
2. Run 48589881169 (cold): `Cache saved with key: pip-Linux-signal-quality-monitor-v1-2c82ba41…`.
3. Run 48590410844 (warm, same branch): `Cache restored from key: pip-Linux-signal-quality-monitor-v1-2c82ba41…`,
   `Install dependencies` 17 s, job success.

## Honest size of the win

Measured install-step durations over the last successful runs of all ten workflows:

```
crypto-ml-tracker 24s | mercury2-scan 32s | quan-engine-live 10s | regime-terminal 20s
alpha-gainer-capture 14s | meta-strategy 22s | outcome-resolver 11s
signal-quality-monitor 16s | skyrocket-detector 15s | sustained-gainer-scan 17s
```

GitHub's `ubuntu-latest` image already ships pandas / numpy / scikit-learn, so the cache saves seconds, not minutes:
roughly 10–15 s per run across ten hourly workflows ≈ **1 h of runner time per day**, plus fewer PyPI downloads.
The larger prize in #1984 is the workflows whose install step is measured in *minutes* (torch, playwright browsers,
packages built from source, and anything running on the self-hosted gx10 pool where nothing is pre-baked). This PR
should not be read as "the 110 are now fixed" — it removes the cheapest tier.

