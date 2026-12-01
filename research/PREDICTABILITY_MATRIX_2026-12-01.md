# Predictability matrix -- 2026-12-01

Pre-registration: `research/prereg_predictability_matrix_2026-11-30.md` (sealed before the first run, unchanged).
Generated: 2026-12-01T07:57:43.367834+00:00

```
cells tried        : 578
series             : 145
cells passing gate : 5
gate               : pooled AUC>=0.55, AUC-null>=0.02, >0.50 in >=2/3 folds, n_test>=500
```

## Per class (each class alone)

| class | cells | series | mean AUC | max AUC | mean lift vs null | cells passing |
|---|---:|---:|---:|---:|---:|---:|
| STOCKS | 249 | 49 | 0.5039 | 0.5546 | +0.0058 | 1 |
| ETF | 102 | 16 | 0.5010 | 0.5605 | +0.0026 | 1 |
| CRYPTO | 90 | 30 | 0.5169 | 0.5525 | +0.0167 | 2 |
| FOREX | 66 | 10 | 0.5058 | 0.5542 | +0.0077 | 1 |
| FUTURES | 49 | 7 | 0.5035 | 0.5321 | +0.0054 | 0 |
| BOND | 22 | 4 | 0.5017 | 0.5227 | +0.0056 | 0 |

## Per class x bar x horizon

| class | bar | h | cells | mean AUC | mean lift | cells passing |
|---|---|---:|---:|---:|---:|---:|
| BOND | 1d | 1 | 4 | 0.5038 | +0.0062 | 0 |
| BOND | 1d | 2 | 4 | 0.5022 | +0.0032 | 0 |
| BOND | 1d | 3 | 4 | 0.4962 | +0.0122 | 0 |
| BOND | 1d | 5 | 4 | 0.5046 | +0.0057 | 0 |
| BOND | 1d | 7 | 4 | 0.4986 | +0.0060 | 0 |
| BOND | 1h | 1 | 1 | 0.4996 | +0.0027 | 0 |
| BOND | 1h | 4 | 1 | 0.5161 | -0.0137 | 0 |
| CRYPTO | 1d | 1 | 10 | 0.5197 | +0.0244 | 1 |
| CRYPTO | 1d | 2 | 10 | 0.5252 | +0.0239 | 0 |
| CRYPTO | 1d | 3 | 10 | 0.5172 | +0.0070 | 0 |
| CRYPTO | 1d | 5 | 10 | 0.5198 | +0.0312 | 0 |
| CRYPTO | 1d | 7 | 10 | 0.5091 | +0.0086 | 0 |
| CRYPTO | 1h | 1 | 20 | 0.5165 | +0.0149 | 0 |
| CRYPTO | 1h | 4 | 20 | 0.5139 | +0.0128 | 1 |
| ETF | 1d | 1 | 16 | 0.5058 | +0.0050 | 0 |
| ETF | 1d | 2 | 16 | 0.5047 | +0.0054 | 0 |
| ETF | 1d | 3 | 16 | 0.5074 | +0.0053 | 0 |
| ETF | 1d | 5 | 16 | 0.5045 | +0.0073 | 0 |
| ETF | 1d | 7 | 16 | 0.4900 | -0.0054 | 0 |
| ETF | 1h | 1 | 11 | 0.5024 | -0.0063 | 0 |
| ETF | 1h | 4 | 11 | 0.4890 | +0.0051 | 1 |
| FOREX | 1d | 1 | 10 | 0.5069 | +0.0051 | 0 |
| FOREX | 1d | 2 | 10 | 0.4973 | +0.0046 | 0 |
| FOREX | 1d | 3 | 10 | 0.4998 | +0.0024 | 0 |
| FOREX | 1d | 5 | 10 | 0.5042 | +0.0057 | 0 |
| FOREX | 1d | 7 | 10 | 0.5082 | +0.0087 | 0 |
| FOREX | 1h | 1 | 8 | 0.5268 | +0.0239 | 1 |
| FOREX | 1h | 4 | 8 | 0.5009 | +0.0063 | 0 |
| FUTURES | 1d | 1 | 7 | 0.5041 | +0.0084 | 0 |
| FUTURES | 1d | 2 | 7 | 0.5018 | +0.0014 | 0 |
| FUTURES | 1d | 3 | 7 | 0.4983 | -0.0030 | 0 |
| FUTURES | 1d | 5 | 7 | 0.4996 | +0.0099 | 0 |
| FUTURES | 1d | 7 | 7 | 0.5000 | +0.0091 | 0 |
| FUTURES | 1h | 1 | 7 | 0.5108 | +0.0105 | 0 |
| FUTURES | 1h | 4 | 7 | 0.5096 | +0.0018 | 0 |
| STOCKS | 1d | 1 | 49 | 0.5075 | +0.0071 | 0 |
| STOCKS | 1d | 2 | 49 | 0.5056 | +0.0063 | 0 |
| STOCKS | 1d | 3 | 49 | 0.5066 | +0.0084 | 1 |
| STOCKS | 1d | 5 | 49 | 0.5022 | +0.0055 | 0 |
| STOCKS | 1d | 7 | 49 | 0.4974 | +0.0008 | 0 |
| STOCKS | 1h | 1 | 2 | 0.5077 | +0.0088 | 0 |
| STOCKS | 1h | 4 | 2 | 0.5040 | +0.0208 | 0 |

## Coverage holes

These classes produced **zero** cells. That is a data/plumbing result, not a null result -- they were not tested:

- OTHER

## Cells that cleared the gate

| class | symbol | bar | h | AUC | null AUC | acc | majority | n_test |
|---|---|---|---:|---:|---:|---:|---:|---:|
| ETF | SPY | 1h | 4 | 0.5605 | 0.4828 | 0.5509 | 0.5373 | 737 |
| STOCKS | PYPL | 1d | 3 | 0.5546 | 0.457 | 0.5379 | 0.515 | 1268 |
| FOREX | USDCHF_X | 1h | 1 | 0.5542 | 0.4886 | 0.5362 | 0.5067 | 7719 |
| CRYPTO | ETHUSDT | 1h | 4 | 0.5525 | 0.4839 | 0.5433 | 0.5105 | 1951 |
| CRYPTO | DOGE-USD | 1d | 1 | 0.5508 | 0.5007 | 0.5392 | 0.516 | 1467 |

## Reading this

A single cell passing is not an edge: with this many trials a few passes are expected from noise alone, so any survivor has to clear a multiplicity correction (Bonferroni over `n_trials`) before it counts. The honest comparison is AUC against the shuffled-label null in the same cell -- not against 0.5.

