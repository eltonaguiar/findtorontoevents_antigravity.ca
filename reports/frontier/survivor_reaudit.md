# Survivor re-audit under the entry-month clustered gate

Gate at 1069 tested specs: t>=4.07 (raw OOS and clustered OOS).

| id | family/universe | OOS n | OOS t | OOS t (clustered) | clusters | clustered CI95 | clears |
|---|---|---|---|---|---|---|---|
| `3a3d7cf96ea5` | breakout/etf_core | 412 | 2.61 | 0.52 | 92 | [-0.3947, 0.5302] | no |
| `6ef834f38625` | breakout/etf_core | 276 | 3.07 | 0.91 | 90 | [-0.4553, 1.0836] | no |
| `08b1513be03e` | drawdown_recovery/etf_core | 120 | 2.96 | 1.82 | 58 | [-0.05, 1.806] | no |
| `61fca928ab48` | breakout/equity_us | 261 | 4.53 | 2.98 | 83 | [0.4818, 2.2808] | no |
| `02940f72d673` | breakout/equity_us | 176 | 3.78 | 2.19 | 79 | [0.2559, 4.4093] | no |
| `75c0a09e6d22` | breakout/equity_us | 197 | 3.63 | 1.69 | 70 | [-0.267, 2.2755] | no |
| `4643a0a344ab` | breakout/equity_us | 164 | 3.38 | 2.04 | 62 | [0.0534, 2.7426] | no |
| `a36b57a81917` | drawdown_recovery/equity_us | 121 | 3.36 | 2.94 | 68 | [0.9239, 5.9488] | no |
| `5c1a4caca200` | rsi_reversion/equity_us | 240 | 3.64 | 4.55 | 89 | [1.5261, 3.6966] | no |
| `69c23cbcbf3d` | xs_momentum/etf_core | 192 | 3.85 | 3.43 | 96 | [0.6165, 2.1599] | no |
| `86e13e2dd62d` | xs_momentum/etf_core | 192 | 4.4 | 4.02 | 96 | [1.4648, 4.4604] | no |
| `ce890a78cad8` | vol_regime/equity_us | 79 | 4.23 | 3.6 | 53 | [1.9336, 7.0358] | no |
| `2f6d51532747` | xs_momentum/etf_core | 192 | 4.16 | 3.6 | 96 | [1.2347, 4.2393] | no |
| `05f6860122a4` | xs_momentum/equity_us | 96 | 5.07 | 5.07 | 96 | [7.1595, 16.1163] | YES |
| `c87ea6850850` | xs_momentum/equity_us | 192 | 4.74 | 3.93 | 96 | [1.647, 4.8812] | no |
| `bd29d6d102df` | xs_momentum/equity_us | 192 | 6.62 | 5.68 | 96 | [6.2095, 12.4955] | YES |
| `e924022875cf` | xs_momentum/equity_us | 96 | 5.14 | 5.14 | 96 | [7.1521, 15.2254] | YES |
| `f50c7dbb34c9` | xs_momentum/equity_us | 192 | 4.58 | 3.76 | 96 | [1.6613, 5.124] | no |
| `97053e7b46c8` | xs_momentum/equity_us | 192 | 6.83 | 5.66 | 96 | [6.62, 13.0296] | YES |
| `c58a33d5c5b3` | xs_momentum/equity_us | 96 | 5.05 | 5.05 | 96 | [8.2294, 17.1643] | YES |
| `9187504f436f` | xs_momentum/equity_us | 192 | 4.9 | 4.01 | 96 | [1.8899, 5.2653] | no |
| `46ccf109b304` | xs_momentum/equity_us | 192 | 6.7 | 5.66 | 96 | [6.386, 12.9785] | YES |
| `84f2cf25494d` | rsi_reversion/single_gld | 41 | 3.98 | 3.9 | 40 | [1.0673, 3.1139] | no |
| `851aaabb5510` | drawdown_recovery/single_gld | 15 | 5.11 | 7.85 | 12 | [1.8584, 3.0454] | YES |
| `ad1569374e1d` | breakout/crypto_majors | 233 | 4.02 | 1.54 | 70 | [-0.3355, 3.0766] | no |
| `aa3796443d1f` | breakout/crypto_majors | 141 | 4.0 | 1.66 | 66 | [-0.7264, 6.1253] | no |
| `eac6f8c4b953` | breakout/equity_us | 243 | 4.55 | 1.98 | 90 | [-0.0016, 2.7395] | no |
| `18b9a7021724` | breakout/equity_us | 117 | 4.34 | 3.49 | 64 | [2.2519, 7.7597] | no |

7 of 28 recorded survivors clear the clustered gate.

A 'no' row is not deleted: it stays in survivors.json for the audit trail with `reaudit.still_clears=false` and is excluded from the digest.
