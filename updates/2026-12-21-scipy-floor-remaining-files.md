# 2026-12-21 — scipy floor in three more requirements files cannot install on Python 3.11

## What was broken

Dependabot PR #2507 (merge `47f356d11`, 14:50Z) raised `scipy>=1.18.1` in several requirements files.
`scipy 1.18.1` requires Python 3.12 or newer and has no `cp311` wheels, so any `pip install` of such a file on
Python 3.11 fails with:

```
ERROR: No matching distribution found for scipy>=1.18.1
```

Earlier today PR #2513 (merge `e07d84a7d`) fixed this in `requirements.txt`, `alpha_engine/requirements.txt` and
`genome/requirements.txt`. The same bump also landed in three more files that #2513 did not cover:

| File | Who installs it | Result before this change |
|---|---|---|
| `claude_gainer_ml/requirements.txt` | `claude-gainer-ml-live.yml`, `claude-gainer-tracker.yml` (both `python-version: '3.11'`) | `Install dependencies` fails |
| `ab_testing_agent/requirements.txt` | no workflow installs it directly | fails if installed on 3.11 |
| `ml_battleground/requirements.txt` | `ml-monthly-retrain.yml` (`python-version: '3.12'`) | installs on 3.12; the floor is wrong only for 3.11 |

Observed: `claude-gainer-ml-live.yml` run 50891407320 (2026-12-21T20:25Z, GitHub-hosted `ubuntu-latest`) failed in
`Install dependencies` with the line above. The same workflow failed the same way on the self-hosted gx10 runner
in run 50845636309 (16:25Z, before it was moved to a hosted runner). The failure is the same on both runners.

## What changed

In each of the three files the single `scipy` line becomes two lines with a per-interpreter marker, the same form
#2513 used:

```
scipy>=1.17.1; python_version < '3.12'
scipy>=1.18.1; python_version >= '3.12'
```

`1.17.1` is the newest `scipy` with `cp311` wheels. Line endings of each file are kept.

## How this was verified

Resolver run on `claude_gainer_ml/requirements.txt` after the change (`uv pip compile --python-version`):

- Python 3.11: exit 0, `scipy==1.17.1`, `xgboost==3.2.0`
- Python 3.12: exit 0, `scipy==1.18.1`, `xgboost==3.5.0`
- Control, the old line `scipy>=1.18.1` on Python 3.11: exit 1, no solution

Not yet verified: a run of `claude-gainer-ml-live.yml` or `claude-gainer-tracker.yml` on this commit.
