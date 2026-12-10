# The meme scanner's significance test could only detect good news

## What the live API said

```
total_scans  213    total_signals 156    resolved 153    overall_win_rate 4.6
significance { is_significant: false, confidence: 'not_significant',
               p_value: 0.9995, z_score: -11.24, sample_size: 153 }
```

A z-score of **-11.24** with `p_value 0.9995` and `not_significant` is not a subtle bug: 153 resolved signals winning 4.6%
of the time is the strongest evidence in the payload, and the payload described it as indistinguishable from chance.

## The code

```php
if ($z < 0) $p_value = 1 - $p_value;   // -11.24 -> 0.9995
$is_sig = ($z > 0 && $p_value < 0.05); // a negative z can never be significant
```

Three defects in four lines:

1. The p-value ladder is one-sided, then mirrored for negative z, so a *bad* result gets `1 - p`.
2. `$is_sig` requires `$z > 0`, so "worse than chance" is unreachable by construction.
3. The ladder has no rungs below `|z| = 1.28`, so everything weaker returned `p = 0.5` and doubling it reported `1.0`.

## The fix

Two-sided p (`2 × one-sided`, capped at 1), an explicit `direction`, and a signature verdict for the negative side:

```php
$one_sided_p = $p_value;
$p_value = min(1.0, 2 * $one_sided_p);
$is_sig = ($p_value < 0.05);
$direction = 'at_or_near_chance';
if ($z >= 1.96) $direction = 'above_chance';
elseif ($z <= -1.96) $direction = 'below_chance';
...
elseif ($is_sig && $z < 0) $confidence = 'significantly_below_chance';
elseif ($z < 0) $confidence = 'trending_negative';
```

Rungs added at `|z|` 1.00 (0.1587), 0.674 (0.25), 0.25 (0.40) so the weak end is not clamped, and `$abs_z` is rounded to 6
places because `0.45 - 0.5` is `-0.04999999999999999` and dropped a rung asymmetrically (45/100 reported `p=0.5` while
55/100 reported `0.3174` for the same |z| = 1.0).

New response keys: `p_value_one_sided`, `test: 'two_sided_binomial'`, `direction`.

## Verified by transcription, not by execution

There is no PHP on this host, so the arithmetic was validated by an exact Python transcription of the patched ladder:

| wins/total | z | old p / sig | new p₂ / sig / confidence |
|---|---|---|---|
| **7/153 (live)** | -11.24 | 0.9995 / **false** | **0.001 / true / significantly_below_chance** |
| 45/100 | -1.00 | 0.9 / false | 0.3174 / false / trending_negative |
| 55/100 | +1.00 | 0.5 / false | 0.3174 / false / trending_positive |
| 65/100 | +3.00 | 0.005 / true | 0.01 / true / significant |
| 20/100 | -6.00 | 0.9995 / **false** | 0.001 / true / significantly_below_chance |
| 7/20 | -1.34 | 0.9 / false | 0.2 / false / insufficient_data |

Symmetric in |z| after the rounding fix. `deploy-findcryptopairs-ftp.yml` ships `findcryptopairs/**` on push to main over the
50webs account, so the live API is the end-to-end check: the `significance` block should read
`p_value 0.001, direction below_chance, confidence significantly_below_chance` for the current sample.
