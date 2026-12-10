# The meme scanner's stats step printed a win rate and never said whether it meant anything

## Why now

Until #1951 the deployed `meme_scanner.php` could not report a win rate below chance: `_mc_binomial_significance()`
mirrored the p-value for negative z and then required `z > 0`. So `Print stats` had nothing truthful to add, and printed
`Win Rate: 4.6%` beside `Avg P&L: -0.43%` with no verdict attached.

That fix is live (`is_significant: true`, `direction: below_chance`, `p_value 0.001`, CI [2.2, 9.1]), so the step can now
say what the numbers mean.

## What the step now emits

```python
_sig = s.get('significance') or {}
if _sig.get('is_significant') and _sig.get('direction') == 'below_chance':
    print('::warning title=meme scanner is significantly BELOW chance::'
          'WR %s%% over n=%s resolved signals, z=%s p=%s, 95%% CI %s-%s. '
          'The scanner buys already-pumped pairs long-only with a 2h horizon; this is a finding about '
          'the strategy, not a failure of this run.' % (...))
elif ... 'above_chance':
    print('::notice title=meme scanner beats chance::...')
elif _sig.get('sample_size'):
    print(' Significance: not distinguishable from chance yet (n=%s, z=%s)' % (...))
```

A warning, not an exit: a strategy being anti-predictive is a finding about the strategy, not a defect in this run. The
annotation is on the page either way.

## Verified before pushing

The embedded script was extracted from the edited YAML, `compile()`d, and run against the **live** stats endpoint with the
real payload. Output:

```
Total Signals: 156
 Win Rate: 4.6%
 Avg P&L: -0.434372549019608%
::warning title=meme scanner is significantly BELOW chance::WR 4.6% over n=153 resolved signals,
  z=-11.24 p=0.001, 95% CI 2.2-9.1. …
 Data Freshness: FRESH
```

`rc = 0`. YAML re-parsed with a strict duplicate-key loader and the step list is intact.
