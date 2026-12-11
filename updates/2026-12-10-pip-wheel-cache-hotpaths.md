# pip caching: 176 workflows install every run, and `cache: 'pip'` is often inert

**Date:** 2026-12-10

## Measurement

Scanned all 422 workflow files on `main`:

| group | count |
|-------|-------|
| runs `pip install` and has *some* cache config | 105 |
| runs `pip install` with **no** cache at all | **176** |
| no pip at all | 141 |

## The subtlety that matters

`cache: 'pip'` on `actions/setup-python` keys off a **dependency file**
(`requirements.txt` / `pyproject.toml`). Plenty of these workflows install packages ad hoc:

```yaml
run: pip install pandas numpy requests aiohttp
```

There is no dependency file to hash, so setup-python logs nothing and caches nothing —
the `cache: 'pip'` line is present but **inert**. `signal-recorder.yml` is the proof: it
*has* `cache: 'pip'`, and its successful run contains zero `Cache restored from key` and
zero `Cache not found for input keys` lines. Sampled ten recent successful scheduled runs:
only two showed any cache activity.

So "has a cache line" is not "is cached".

## What this PR does

Adds an explicit wheel cache before the install step in five busiest ad-hoc installers:

`system-health-check`, `obi-snapshot`, `signal-recorder`, `prediction-quality-tracker`,
`dashboard-pick-trader`.

```yaml
- name: Cache pip wheels
  uses: actions/cache@v6
  with:
    path: ~/.cache/pip
    key: pip-${{ runner.os }}-${{ hashFiles('**/requirements*.txt') }}-wheel-v1
    restore-keys: |
      pip-${{ runner.os }}-
```

A wheel cache works regardless of whether a requirements file exists: with no file the
key is constant per OS, and pip itself validates package versions, so a stale wheel set is
harmless (it is consulted, not trusted).

## Verification

- All five files parse as YAML, one job each.
- Step order asserted per file: cache step sits **after** `setup-python` and **before** the
  pip install step (`cache_before_install: True` for each).
- `actions/cache@v6` verified to exist (latest release v6.1.0) and to be the repo's existing
  convention — 20 other workflows already pin `@v6`.

## Not done here

The other ~171 workflows with uncached pip installs. Blind-editing that many YAML files in
one pass is how a fleet breaks; the remaining set is tracked in a follow-up issue so it can
land in batches and be validated the same way.
