# gha-quality-framework: a missing baseline is now an error, not "advisory mode"

## What was wrong

```yaml
if [ -f GHACTIONS_LIVE/gha_quality_baseline.json ]; then
  python3 tools/gha_quality_framework.py --check --baseline GHACTIONS_LIVE/gha_quality_baseline.json
else
  echo "no baseline yet - advisory mode (first run writes it)"
  python3 tools/gha_quality_framework.py --dry-run > /dev/null
fi
```

The `else` branch logged a reassuring line and **exited 0**. So the Q-rule gate blocked nothing whenever its baseline was
missing - the exact "a gate that cannot fail is not a gate" shape.

That was not hypothetical. On 2026-12-09T18:21Z run `48372725131` had no baseline and reported advisory mode. The baseline
then appeared at 23:16Z inside commit `528fefed758` - *"Update DNA picks 2026-12-09-23:15 [skip ci]"* - an unrelated data
commit that swept it in. Nothing in this workflow has ever written that file.

Which means the gate was decorative for a while, became real by accident, and could become decorative again the moment a
scoped `git add` or a clean checkout drops the file.

## The change

Absence now fails with a name and an instruction:

```
::error title=gha-quality baseline missing::GHACTIONS_LIVE/gha_quality_baseline.json is absent, so the Q-rule gate
cannot block anything. Re-create it deliberately with 'python3 tools/gha_quality_framework.py --write-baseline
GHACTIONS_LIVE/gha_quality_baseline.json' and commit it - do not let this run pass in advisory mode.
```

Deliberately **not** auto-recreating the baseline: that would silently accept whatever the tree looks like at that moment,
and a gate that re-baselines itself on demand is only a slightly louder version of the defect. Re-creating it is a
reviewable act.

## Verification

- `yaml.safe_load` parses; step count unchanged.
- Live behaviour on `main` before the change: run `48442089579` printed `--check (baseline): 0 NEW blocking violation(s) of
  52 total` - the enforced path, which this change leaves untouched.
- The failure path cannot be exercised without removing a committed file; it is a two-line shell branch and the message is
  the test.

## Why it matters more than a lint

The corpus had this workflow as `MASKED` on the belief that `GHACTIONS_LIVE/` was absent from main. It is not - the file is
there, 9,709 B - so the verdict was corrected to `GREEN_VERIFIED` in the same cycle. This change closes the gap between
"the baseline happens to exist" and "the baseline is required".
