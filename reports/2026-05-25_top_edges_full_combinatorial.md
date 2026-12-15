# Top Edges — Full Combinatorial Audit (2026-05-25)

Generated: 2026-12-15T01:50:09Z
Window: last 90d closed picks

## Criteria

PROVEN = WR_shrunk>=55%, PF>=1.5, n>=20, holdout_pass (PF>=1.2 on both 60/40 chrono splits), Bonferroni-adjusted alpha=0.05/670=7.463e-05. Enumerates all C(7,3)+C(7,4)=70 tag-dim combos across [trust,conf,rr,fam,dir,score_dec,source]; cap top-200 cells per class by n. n_proven_dedup reruns the same enumeration on rows deduped by pick identity (symbol+created_at+direction), alpha=0.05/670=7.463e-05.

- Total cells evaluated (after n>=20 + top-200/class cap): **670**
- Dim combos enumerated per pick: **70** (C(7,3)+C(7,4))
- Bonferroni alpha: **7.463e-05**

## Per-class summary

| Class | n_closed | cells | holdout_pass | bonf_pass | n_proven (all) | proven listed (cap 10) | PROVEN unadj | Top edge |
|---|---|---|---|---|---|---|---|---|
| BOND | 32 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| COMMODITY | 95 | 70 | 27 | 0 | 0 | 0 | 10 | trust=UNK & conf=C0.60-0.70 & fam=mean_reversion (PF 21.235, WR_s 68.89%, n 25) |
| CRYPTO | 2111 | 200 | 13 | 9 | 8 | 8 | 10 | trust=UNK & conf=C0.75-0.80 & score_dec=S50 (PF 2.552, WR_s 70.16%, n 171) |
| EQUITY | 248 | 200 | 89 | 89 | 88 | 10 | 10 | trust=UNK & rr=RR>=2.0 & fam=mean_reversion (PF 102.627, WR_s 81.03%, n 38) |
| ETF | 30 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| FOREX | 475 | 200 | 19 | 9 | 0 | 0 | 10 | trust=UNK & conf=C>=0.90 & fam=regime (PF 14.711, WR_s 75.0%, n 44) |
| FUTURES | 19 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| INDEX | 1 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| MEMECOIN | 5 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| UNKNOWN | 1 | 0 | 0 | 0 | 0 | 0 | 0 | — |

## PROVEN (Bonferroni + holdout) — top 5 per class

### BOND
_No cells passed all gates._

### COMMODITY
_No cells passed all gates._

### CRYPTO
| Cell | n | WR | WR_shrunk | PF | train_pf | holdout_pf |
|------|---|----|-----------|----|----------|------------|
| trust=UNK & conf=C0.75-0.80 & score_dec=S50 | 171 | 72.51% | 70.16% | 2.552 | 2.365 | 3.015 |
| trust=UNK & conf=C0.75-0.80 & dir=LONG | 182 | 66.48% | 64.85% | 1.975 | 1.62 | 8.517 |
| trust=UNK & conf=C0.75-0.80 & source=alpha_engine | 179 | 66.48% | 64.82% | 1.962 | 1.605 | 8.517 |
| conf=C0.75-0.80 & dir=LONG & source=alpha_engine | 179 | 66.48% | 64.82% | 1.962 | 1.605 | 8.517 |
| trust=UNK & conf=C0.75-0.80 & dir=LONG & source=alpha_engine | 179 | 66.48% | 64.82% | 1.962 | 1.605 | 8.517 |

### EQUITY
| Cell | n | WR | WR_shrunk | PF | train_pf | holdout_pf |
|------|---|----|-----------|----|----------|------------|
| trust=UNK & rr=RR>=2.0 & fam=mean_reversion | 38 | 97.37% | 81.03% | 102.627 | 89.778 | 99.0 |
| rr=RR>=2.0 & fam=mean_reversion & dir=LONG | 38 | 97.37% | 81.03% | 102.627 | 89.778 | 99.0 |
| rr=RR>=2.0 & fam=mean_reversion & source=alpha_engine | 38 | 97.37% | 81.03% | 102.627 | 89.778 | 99.0 |
| trust=UNK & rr=RR>=2.0 & fam=mean_reversion & dir=LONG | 38 | 97.37% | 81.03% | 102.627 | 89.778 | 99.0 |
| trust=UNK & rr=RR>=2.0 & fam=mean_reversion & source=alpha_engine | 38 | 97.37% | 81.03% | 102.627 | 89.778 | 99.0 |

### ETF
_No cells passed all gates._

### FOREX
_No cells passed all gates._

### FUTURES
_No cells passed all gates._

### INDEX
_No cells passed all gates._

### MEMECOIN
_No cells passed all gates._

### UNKNOWN
_No cells passed all gates._
