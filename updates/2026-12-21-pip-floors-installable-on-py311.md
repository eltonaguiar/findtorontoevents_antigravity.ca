# 2026-12-21 — pip floors raised past the Python 3.11 interpreters (CI Tests + ARM runners red)

## What was broken

On 2026-12-21 between 13:54Z and 15:08Z dependabot merged five `deps(pip)` /
`deps(genome)` PRs into `main`:

| PR | merged (UTC) | change |
|---|---|---|
| #2505 | 13:54 | `xgboost>=1.7.0` → `>=3.4.1` (`Kimi_Agent_AI Algorithm Prompting Guide/requirements.txt`, `alpha_engine/requirements.txt`) |
| #2507 | 14:50 | `scipy>=1.10.0` → `>=1.18.1` (`requirements.txt`) |
| #2509 | 14:10 | `matplotlib>=3.7.0` → `>=3.11.2` |
| #2511 | 14:50 | `scipy>=1.11.0` → `>=1.18.1` (`genome/requirements.txt`) |

`scipy 1.18.1` and `xgboost 3.4.1` both declare `requires_python >=3.12`
(PyPI JSON `info.requires_python`; `scipy-1.18.1` ships only `cp312` wheels).
This repo runs Python 3.11 in two places:

1. **`CI Tests`** — `ci-tests.yml` matrix `["3.11", "3.12"]` on `push`/`schedule`
   (`.github/workflows/ci-tests.yml:210`).
2. **The self-hosted ARM runners** (`gx10-arm64-linux-2/3`) — Python `3.11.18`
   is what their toolcache resolves to (2,331 log lines vs 531 for 3.12 in
   today's failed-run logs).

Result: every `pip install -r requirements.txt` / `-r alpha_engine/requirements.txt`
on 3.11 fails with

```
ERROR: No matching distribution found for scipy>=1.18.1
```

and `CI Tests` has been red on `main` since `47f356d11` (#2507): runs
`50826603070` (push), `50844614879` (schedule), `50818867935` (push),
`50815967870` (push) all fail in `Install dependencies`, which then makes
`Combine and ratchet` fail with `a test shard did not pass (failure); no
coverage verdict is possible`.

Why the PRs merged green: `ci-tests.yml:210` runs the 3.11 leg **only on
non-`pull_request` events** (`pull_request` → `["3.12"]` only, a deliberate
cost cut from 2026-12-11, see the comment block above that line). The 3.12
leg installed `scipy 1.18.1` fine, so every dependabot PR reported all checks
`SUCCESS` and auto-merged. The interpreter that breaks is the one the PR gate
never exercises.

## What changed

The floors are now expressed per interpreter with PEP 508 environment markers,
so a 3.12-only release can never again be chosen as the floor for a 3.11
install:

```
scipy>=1.17.1; python_version < '3.12'
scipy>=1.18.1; python_version >= '3.12'
```

- `requirements.txt`, `alpha_engine/requirements.txt`, `genome/requirements.txt`:
  `scipy` split as above.
- `alpha_engine/requirements.txt`: `xgboost>=2.0.0` → split
  `xgboost>=3.2.0; python_version < '3.12'` / `xgboost>=3.4.1; python_version >= '3.12'`.
  (On 3.11 the xgboost floor actually **rises** from 2.0.0 to 3.2.0 — 3.2.0 is
  the newest release whose wheels install on 3.11.)

`1.17.1` is the newest `scipy` with `cp311` wheels (`pip index versions scipy
--python-version 3.11` → `1.17.1`; `requires_python>=3.11`). Nothing in the repo
needs 1.18: every `scipy` import is `stats`, `optimize.minimize`,
`cluster.hierarchy`, `spatial.distance` — APIs stable since 1.x.

`matplotlib>=3.11.2` (#2509) is left alone: it declares `requires_python>=3.11`
and ships `cp311` wheels, so it is not part of this breakage.

Line endings: all three files are CRLF and were edited byte-wise to keep every
line CRLF.

## Why not the alternative fixes

- **Drop the 3.11 leg from CI** — hides the incompatibility from the only gate
  that runs on `main`, while the ARM runners keep running 3.11. The breakage
  would move from "CI red" to "every self-hosted workflow that installs these
  files red on its next cache miss".
- **Pin `scipy<1.18`** — loses 1.18 for the 3.12 users and dependabot still
  proposes the bump weekly. The marker form keeps the newest version on each
  interpreter and makes the 3.12-only nature of a release visible in the diff.

## Follow-up for the owner (not done here, needs a policy decision)

The hole that let this through is structural: a dependency PR is gated only on
3.12 while `main` and the self-hosted fleet run 3.11. Two options, either is
sufficient:

1. Add a cheap `pull_request` job that only does `pip install --dry-run -r
   requirements.txt -r alpha_engine/requirements.txt` on 3.11 (seconds, no test
   run), or
2. Pin `dependabot.yml` `ignore` rules / move the ARM fleet and the CI floor to
   3.12 together.

Not changed in this PR because it is a cost/policy choice, not a repair.

## How this was verified

- `uv pip compile --python-version 3.11 "scipy>=1.18.1"` → rc=1
  `Because the requested Python version (>=3.11) does not satisfy` (reproduces
  the CI failure).
- `uv pip compile --python-version 3.12 "scipy>=1.18.1"` → rc=0 `scipy==1.18.1`
  (explains why the dependabot PRs were green).
- Patched `alpha_engine/requirements.txt` lines resolve on both interpreters:
  py3.11 → `scipy==1.17.1 xgboost==3.2.0`; py3.12 → `scipy==1.18.1 xgboost==3.5.0`.
- The authoritative check is the `CI Tests` run on this branch (3.11 + 3.12
  legs, `Install dependencies`), recorded on the PR.
