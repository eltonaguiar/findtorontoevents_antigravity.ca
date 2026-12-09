# Three chronic GHA reds repaired: resolver crash, regime push hang, guard flag

**Date:** 2026-12-08
**Workflows:** Unified Audit Dashboard, Regime Terminal – HMM Live Scanner, Protected Path Guard
**Evidence:** run ids cited per section, taken from the public run/annotation views.

---

## 1. Unified Audit Dashboard — `UnboundLocalError: pp_price`

**Runs:** 48091576125, 48063905477, 48064266803 (identical annotation)
**Where:** `audit_trail/universal_pick_resolver.py`, step "Resolve active picks"

`pp_price` was assigned only inside the close-approx fallback:

```python
if result is None and not pick.get("_intrabar_no_postentry_bars"):
    pp_price = _per_pick_price(...)   # only here
...
"current_price_at_resolve": pp_price,  # intrabar path -> NameError
```

Any pick resolved by the intrabar replay reached the row builder with `pp_price`
unbound, so the step died and took the whole dashboard job with it. This was the
normal path (bars exist for most picks), not an edge case.

**Fix**

* `pp_price = None` is initialised before the replay, with a comment naming the bug.
* The row build is extracted to `_build_resolved_row(pick, reason, exit_price,
  pnl_pct, res_method, pp_price, now)` so the invariant is testable.
* `current_price_at_resolve` is `pp_price if pp_price is not None else exit_price`:
  an intrabar hit resolves on the touched level, so the exit price is the honest
  value; a close-approx resolution keeps its per-pick snapshot price.

**Tests:** `tests/test_universal_pick_resolver.py::test_intrabar_resolution_does_not_need_a_close_approx_price`
and `::test_close_approx_resolution_keeps_the_per_pick_price`. 8 passed.

---

## 2. Regime Terminal – HMM Live Scanner — commit step killed at 5 min

**Runs:** 48144374683, 48139084350, 48004744166

The commit step wrapped `safe_push.sh` in its own 3-attempt loop, and each attempt
began with an **unbounded** `git pull --rebase origin main`. `safe_push.sh` already
pulls with a 90 s network timeout and retries 8× with backoff under its own 270 s
budget, so one slow pull plus the nested budget blew the step's `timeout-minutes: 5`.
The commit had already succeeded when the job was killed — the state was written and
the run still read red.

**Fix** (`regime-terminal.yml`)

* Remove the unbounded pull and the outer retry loop; call `safe_push.sh` once.
* `SAFE_PUSH_BUDGET_SEC: '240'`, `timeout-minutes: 10` so the budget fits inside the step.
* A failed push still fails the job with a named error.

---

## 3. Protected Path Guard — `unrecognized arguments: --merge-base`

**Run:** 48119068990 (exit 2 on a branch that deleted nothing)

On `pull_request` the checkout pins the PR **head**, so the guard *script* can be an
older revision than the workflow (the workflow comes from the merge ref). An older
`tools/protected_path_guard.py` has no `--merge-base`, argparse exits 2, and exit 2 is
documented as "range could not be resolved" — so a correct branch was reported as a
deletion finding.

**Fix** (`protected-path-guard.yml`)

* Range endpoints move to `env:` (no expression interpolation into the shell).
* The flag is feature-detected (`--help | grep -- --merge-base`) and only passed when
  the checked-out script supports it; otherwise the tool re-anchors the range itself.
* Exit 2 keeps its meaning: only a genuinely unresolvable range fails.

**Tests:** `python3 tests/test_protected_path_guard.py` → 19 tests OK.

---

## Verification

```
python -c "import yaml; yaml.safe_load(open('.github/workflows/protected-path-guard.yml')); yaml.safe_load(open('.github/workflows/regime-terminal.yml'))"   # OK
python3 tests/test_protected_path_guard.py                    # 19 tests OK
python -m pytest tests/test_universal_pick_resolver.py -q      # 8 passed
```

The real gate is the next scheduled run of each workflow; all three are cron-driven,
so a green run after merge is the acceptance evidence.

## Not fixed here

* The 4th Unified Audit Dashboard failure (48063705527) is a deploy-freshness error:
  the live payload URL returned 404 — publishing/Pages availability, not a code defect.
* The remaining Protected Path Guard reds are true positives: those branches really do
  delete `updates/`, `research/theory_lab/` or `docs/strategy_hub/` files.
