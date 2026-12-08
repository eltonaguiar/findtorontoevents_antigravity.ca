# 2026-12-08 — Why `hardening gates` fails ~80% of the time, and what the Render-time gate refuses on

## Where the workflow lives

`hardening gates` is **not** in this repository. It is
[`.github/workflows/gates.yml`](https://github.com/eltonaguiar/antigravity_review_Nov192026/blob/main/.github/workflows/gates.yml)
in `eltonaguiar/antigravity_review_Nov192026` — the same repo PR #23 targets. A
grep for `Render-time gate` in *this* repo's `.github/workflows/` returns nothing,
which is why the workflow looked undocumented here.

One job (`gates`) with **29 steps**, almost all of them fail-closed gates:
promotion gate (PBO/DSR), published-page claim checks, DSR disclosure, cost basis,
cluster/`t` reproduction, EQ-05 re-scope, live-picks book, and finally the
render-time gate. Any one of them failing fails the job.

## The rate

Census window 2026-12-08T03:24Z → 05:51Z (from `reports/gha_jobs_ledger_20261208.json`):

| | |
|---|---|
| runs | 40 |
| failure | 31 |
| success | 7 |
| no verdict yet | 1–2 (still in flight at the snapshot) |
| cancelled | 0 |

31 of 38 verdicts at the quoted snapshot = **81.6%**; 31 of 39 once one of the two
in-flight runs completed green = **79.5%**. The user's "81%" is the snapshot with
two runs still in flight. Both are the same finding.

Failing step distribution across the 31:

| failures | step |
|---:|---|
| 20 | `Render-time gate (fail closed)` |
| 3 | `Forward registry mirror equals the source of record (fail closed)` |
| 3 | `EQ-05 re-scope gate (proxy claim withdrawn)` |
| 2 | `Declared cost is the basis of every published statistic` |
| 1 | `Gate acceptance tests` |
| 1 | `Every published cluster/t field reproduces from its own ledger` |
| 1 | `Published gate claims match the gate stamp` |

20 of 31 failures, and all 20 on `main`, are the render-time gate.

## What the Render-time gate is

```yaml
- name: Render-time gate (fail closed)
  run: python tools/gate_render.py --stamp
```

`tools/gate_render.py` re-enforces at page-build time the rules a required check
could otherwise be bypassed on. It exits **0** clean, **1** blocked, **2** cannot
evaluate, and refuses on any of:

1. **any P0 check in `docs/action_status.json` whose state is `FAIL`** — the
   blocking rule;
2. **stale thresholds** — the status must stamp the sha256 + revision of the
   thresholds it was judged against, and that stamp must match the current file;
3. **a row advertised as CANDIDATE/FORWARD/PROVEN that does not clear BOTH
   `DSR >= 0.95` and `PBO <= 0.05`**;
4. **price identity** — every advertised row (including GATE) must be rated PASS
   by `price_identity_gate.json`; `UNEVALUABLE` and unrated block too. Only a GATE
   row that declares, on both sides, that it makes no return claim is exempt.

## What it was actually refusing on

Reproduced by running the gate at the sha of two failing runs:

```
run 47985646397  sha b8cadbe  2026-12-08T04:19:21Z
run 47991638963  sha 6b00efc  2026-12-08T05:06:29Z
```

Both print the identical two reasons:

```
BLOCKED (2 reasons)
  - P0 T1 is FAIL: fresh=True closed_tests=0; registry runnable=8/9 blocked=1
  - P0 T4 is FAIL: within=18.3 matched=383 median_cost=13.5 fill_convention=documented
```

So the gate was refusing on **two genuinely open P0s**, not on flakiness:

* **T1** — the forward registry has a runnable coverage gap (`8/9` runnable, one
  blocked) and **zero closed forward trades**;
* **T4** — only **18.3%** of fills reproduce within cost tolerance out of 383
  matched trades (median cost 13.5 bps), below the gate's bar.

Those two are exactly the P0s our own PR #23 is carrying (T1 `PENDING`, T4
`FAIL`), so the red was reporting real state.

On the current tip (`9c490e6`) the same command prints:

```
CLEAN: no P0 failures, thresholds current, no CANDIDATE/FORWARD/PROVEN row
without BOTH a DSR>=0.95 and a PBO<=0.05 pass
```

The two P0s closed upstream at ~05:19Z, and the run at 05:19:47 was the first
green one.

## The one non-P0 failure at 05:44Z

Run `47996664676` (`a85f218`) failed on **`Published gate claims match the gate
stamp`**, not on the gate itself:

```
FAIL state.json: claims 'gate is CLEAN' but gate_stamp.json is BLOCKED
FAIL state.json: quotes 14 pass / 0 fail but gate_stamp.json reads 14 pass / 1 fail
FAIL strategies_merged.html: claims 'Gate status: CLEAN' but gate_stamp.json is BLOCKED
... 11 claim failures across 2 files
gate phrases: 36 claim(s) checked across 388 shipped files | gate_stamp BLOCKED (14 pass / 1 fail)
```

At that commit `gate_render.py` itself was already CLEAN, but the **committed**
`docs/gate_stamp.json` still said BLOCKED, while `action_status.json`,
`strategies_merged.html` and `state.json` advertised "CLEAN, 14 pass / 0 fail".
That is a restamp race: the stamp is a committed derived artifact, `gates.yml`
only uploads it as an artifact rather than committing it, so the stamp and the
pages that quote it can land in different commits. Current main is consistent
again (`check_gate_phrases.py` → rc 0, 9 claims across 388 files).

## Why the workflow as a whole is at ~80%

1. **Fail-closed fan-in.** 29 independent gates in one job; the job is red if any
   one is red. The chance that a random commit clears all 29 is the product of 29
   probabilities.
2. **Push volume.** 40 runs in 2h27m — roughly one every 4 minutes, because
   several agents push to `main` continuously. Each push re-runs all 29.
3. **A real blocking P0 open for ~2 hours.** T1 and T4 were FAIL from before
   03:24 until 05:19, so *every* push in that window was guaranteed red at the
   render gate — 20 of the 31 failures.
4. **A derived-artifact restamp race** on the way back to green (the 05:44 run).

None of this is a flaky gate: each failure names a specific unmet predicate, and
the two big ones are the two P0s the project already tracks.

## Not fixed here

* T1 and T4 are still what makes the gate red whenever the registry metadata or
  the fill convention regresses. Their fix is PR #23's subject, not this note's.
* The restamp race is fixable by having `gates.yml` commit `docs/gate_stamp.json`
  (or by having the phrase checker compare against the stamp the gate just
  produced, not the committed one). Not changed here — it is a review-repo
  workflow and a data-commit policy decision.
