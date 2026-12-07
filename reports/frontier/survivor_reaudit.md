# Survivor re-audit under the entry-month clustered gate

Gate at 1044 tested specs: t>=4.07 (raw OOS and clustered OOS).

| id | family/universe | OOS n | OOS t | OOS t (clustered) | clusters | clears |
|---|---|---|---|---|---|---|
| `3a3d7cf96ea5` | breakout/etf_core | 412 | 2.61 | 0.53 | 92 | no |
| `6ef834f38625` | breakout/etf_core | 276 | 3.07 | 0.91 | 90 | no |
| `08b1513be03e` | drawdown_recovery/etf_core | 120 | 2.96 | 1.82 | 58 | no |
| `61fca928ab48` | breakout/equity_us | 261 | 4.53 | 2.98 | 83 | no |
| `02940f72d673` | breakout/equity_us | 176 | 3.78 | 2.19 | 79 | no |
| `75c0a09e6d22` | breakout/equity_us | 197 | 3.63 | 1.69 | 70 | no |
| `4643a0a344ab` | breakout/equity_us | 164 | 3.38 | 2.04 | 62 | no |
| `a36b57a81917` | drawdown_recovery/equity_us | 121 | 3.37 | 2.95 | 68 | no |
| `5c1a4caca200` | rsi_reversion/equity_us | 240 | 3.64 | 4.56 | 89 | no |
| `69c23cbcbf3d` | xs_momentum/etf_core | 192 | 3.85 | 3.43 | 96 | no |
| `86e13e2dd62d` | xs_momentum/etf_core | 192 | 4.41 | 4.02 | 96 | no |
| `ce890a78cad8` | vol_regime/equity_us | 79 | 4.24 | 3.61 | 53 | no |
| `2f6d51532747` | xs_momentum/etf_core | 192 | 4.17 | 3.6 | 96 | no |
| `05f6860122a4` | xs_momentum/equity_us | 96 | 5.07 | 5.07 | 96 | YES |
| `c87ea6850850` | xs_momentum/equity_us | 192 | 4.75 | 3.93 | 96 | no |
| `bd29d6d102df` | xs_momentum/equity_us | 192 | 6.63 | 5.69 | 96 | YES |
| `e924022875cf` | xs_momentum/equity_us | 96 | 5.15 | 5.15 | 96 | YES |
| `f50c7dbb34c9` | xs_momentum/equity_us | 192 | 4.59 | 3.77 | 96 | no |
| `97053e7b46c8` | xs_momentum/equity_us | 192 | 6.84 | 5.67 | 96 | YES |
| `c58a33d5c5b3` | xs_momentum/equity_us | 96 | 5.06 | 5.06 | 96 | YES |
| `9187504f436f` | xs_momentum/equity_us | 192 | 4.91 | 4.02 | 96 | no |
| `46ccf109b304` | xs_momentum/equity_us | 192 | 6.71 | 5.67 | 96 | YES |
| `84f2cf25494d` | rsi_reversion/single_gld | 41 | 3.99 | 3.91 | 40 | no |
| `851aaabb5510` | drawdown_recovery/single_gld | 15 | 5.11 | 7.85 | 12 | YES |
| `ad1569374e1d` | breakout/crypto_majors | 233 | 4.02 | 1.54 | 70 | no |
| `aa3796443d1f` | breakout/crypto_majors | 141 | 4.0 | 1.66 | 66 | no |
| `eac6f8c4b953` | breakout/equity_us | 243 | 4.55 | 1.98 | 90 | no |
| `18b9a7021724` | breakout/equity_us | 117 | 4.34 | 3.49 | 64 | no |

7 of 28 recorded survivors clear the clustered gate.

A 'no' row is not deleted: it stays in survivors.json for the audit trail with `reaudit.still_clears=false` and is excluded from the digest.
