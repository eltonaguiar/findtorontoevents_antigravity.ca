# DB verification of /audit4, the MEME alias gap, and the model-pick merge bypass

Date: 2026-12-15. Author: buffy. Paper/research only. No promotion, no sizing change.

This doc covers three things found by querying the live 50webs databases:

1. A verification that the /audit4 intrabar truth reproduces exactly from the DB.
2. A fix for a class-key mismatch that made MEME print a dash for a class with 104 rows.
3. A fix for a side channel that let a failing class re-enter as STRONG_BUY.

It also records two findings in other databases that need an owner decision, not a code change.

---

## 1. What was broken

### 1a. MEME printed a dash for a class that has data

`/audit4` and `money_ready_verdict.json` showed `MEME: intrabar_truth = null`. The database has the rows, under a different label:

```
at_signal_outcomes, asset_class enum values:
  CRYPTO 45957, MEMECOIN 2463, FOREX 2445, EQUITY 1065, COMMODITY 646,
  ETF 362, FUTURES 248, BOND 124, (blank) 22, UNKNOWN 1
```

There is no `MEME` value. The DB enum is `MEMECOIN`. The verdict file's class key is `MEME`. The lookup in `_intrabar_truth_map()` keys on the DB value, so `MEME` never matched and the page printed a dash.

Koda reported this on 2026-12-14. This doc confirms it at the source and fixes it.

### 1b. The model-pick merge bypassed the class gate

`tools/merge_model_picks.py` appends rows from `picks_now_model_finpredict_v4.json` into `picks_now.json` after `picks_now_professional.py` has already applied the class gate. It appended them verbatim, with no direction re-check.

That file holds 3 picks: TLT, SGOV, BND, all `BOND` / `STRONG_BUY`. BOND's own intrabar truth is n=43, WR 7.0%, PF 0.293. So a class the gate blocks could still supply STRONG_BUY through the merge step. On the next scheduled run that would have been 3 of the 23 misses the gate was written to remove.

---

## 2. What changed

### 2a. `alpha_engine/money_ready_verdict.py` - alias at read time

After the per-class map is built, two aliases are resolved:

```python
for alias, canonical in (("MEME", "MEMECOIN"), ("PENNY", "PENNY_STOCK")):
    if alias not in out and canonical in out:
        out[alias] = dict(out[canonical], alias_of=canonical)
```

Read-time only. Neither the DB enum nor the published `MEME` key is renamed, because both are owned by other producers. The alias is tagged `alias_of` so a reader can see it is not a separate measurement.

### 2b. `tools/merge_model_picks.py` - gate every merged pick

Each model pick now passes `apply_class_fail_gate()` before it is appended. A demoted pick gets `direction = WATCH`, `intrabar_gate = "BLOCKED"`, and `intrabar_gate_note` with the reason. The merge count line now reports how many were demoted.

The import is guarded: if the gate module cannot be imported, the merge still runs (fail open), so a broken import cannot stop the page from updating.

---

## 3. How it was verified

### 3a. The page reproduces exactly from the DB

I ran the generator's own query (`_intrabar_truth_map`, `intrabar_status IN ('TP_HIT','SL_HIT')`) against the live DB and compared it to `audit_dashboard/data/money_ready_verdict.json`:

| class | page n / wr / pf | DB n / wr / pf | match |
|---|---|---|---|
| CRYPTO | 4013 / 0.3598 / 1.0257 | 4013 / 0.3598 / 1.0257 | exact |
| EQUITY | 434 / 0.5783 / 1.1659 | 434 / 0.5783 / 1.1659 | exact |
| FUTURES | 103 / 0.4272 / 1.3330 | 103 / 0.4272 / 1.3330 | exact |
| COMMODITY | 255 / 0.4039 / 1.0662 | 255 / 0.4039 / 1.0662 | exact |
| FOREX | 712 / 0.3048 / 0.6265 | 712 / 0.3048 / 0.6265 | exact |
| ETF | 75 / 0.0667 / 0.0796 | 75 / 0.0667 / 0.0796 | exact |
| BOND | 43 / 0.0698 / 0.2925 | 43 / 0.0698 / 0.2925 | exact |
| MEME | null | 104 / 0.2885 / 0.6222 (as MEMECOIN) | was the bug |

All seven classes with rows match to the last digit. The page's headline numbers are not estimates; they are the DB.

Note on the filter, because it is easy to misread: the truth counts only `TP_HIT` and `SL_HIT`. It excludes `TIME_EXIT` (43,206 rows). A plain `intrabar_status IN ('TIME_EXIT','SL_HIT','TP_HIT')` query gives CRYPTO n=43,027, which is not the page's number and is not a disagreement - it is a different row set.

### 3b. MEME now resolves

```
MEME        {'n': 104, 'wr': 0.2885, 'pf': 0.6222, 'alias_of': 'MEMECOIN'}
MEMECOIN    {'n': 104, 'wr': 0.2885, 'pf': 0.6222}
PENNY_STOCK None
```

`PENNY_STOCK` stays null because it genuinely has no rows: 0 in `at_signal_outcomes`, 567 picks in `trading_picks_v2`, 1,029 in `penny_picks`. That is a data gap, not a label bug, and it needs a backfill decision.

### 3c. The merge gate demotes

Test with three synthetic picks not already in the destination:

```
[merge_model_picks] gated ZZBONDTEST:  class_intrabar_below_bar(BOND n=43 wr=7% pf=0.293)
[merge_model_picks] gated ZZETFTEST:   class_intrabar_below_bar(ETF n=75 wr=6.7% pf=0.08)
[merge_model_picks] gated ZZCRYPTOTEST: class_intrabar_FAIL(CRYPTO n=4013 wr=36% pf=1.026)
[merge_model_picks] merged 3 new picks (3 demoted by the class gate), skipped 0 duplicates

ZZBONDTEST   class=BOND   dir=WATCH  gate=BLOCKED
ZZETFTEST    class=ETF    dir=WATCH  gate=BLOCKED
ZZCRYPTOTEST class=CRYPTO dir=WATCH  gate=BLOCKED
```

All three STRONG_BUY/BUY labels became WATCH.

### 3d. Existing tests still pass

```
python -m unittest tests.test_picks_now_class_gate tests.test_pro_level_intrabar_gate
Ran 26 tests in 0.007s
OK
python -m py_compile tools/merge_model_picks.py alpha_engine/money_ready_verdict.py
COMPILE_OK
```

---

## 4. Two findings that need an owner decision

### 4a. Sports betting has no edge, now measured

`ejaguiar1_sportsbet.lm_sports_clv` holds 10,127 rows with `opening_implied_prob` and `closing_implied_prob`, 2026-02-11 to 2026-12-15. Closing line value is the honest test of a betting edge: if you beat the close, you had an edge before the result was known.

```
pooled mean CLV over 10,127 rows: -0.00048
basketball_ncaab  n=7454  mean -0.00086  t=-0.93
basketball_nba    n=1680  mean +0.00095  t=+0.32
soccer_usa_mls    n=885   mean -0.00004  t=-0.62
```

No sport clears t=2. The pooled mean is negative. This lane has no edge, and it is the first time it has been measured this way. No code change; recorded so nobody cites it as a candidate.

### 4b. `pattern_trials.t_stat` is a rescaled mean, not a test statistic

`ejaguiar1_backtests.pattern_trials` has 3,644 rows and 7 flagged `survived_bonferroni=1`. The table has no dispersion column - no std, no SE, no variance. So the t-stat cannot have been computed from anything in the table.

The four `spinning_top` rows at n=51,281 prove it:

| variant | excess_pct | t_stat | implied SE = excess/t |
|---|---|---|---|
| inj80bp | 0.793282 | 91.1434 | 0.008704 |
| inj40bp | 0.393282 | 45.5065 | 0.008642 |
| inj20bp | 0.193282 | 22.1665 | 0.008720 |
| inj10bp | 0.093282 | 10.7760 | 0.008656 |

The implied SE is constant to three digits. `t_stat` is `excess_pct / 0.0087`. It carries no information beyond the mean, so `survived_bonferroni` is a threshold on a mean, not a significance test. The 7 "survivors" are not survivors.

This matters because it is the only pre-computed multiplicity ledger in these databases, and the /audit4 page needs a per-class trial count. It cannot be sourced from here until the t-stat is fixed. No code change made - the generator is not in this repo.

---

## 5. Files changed

- `alpha_engine/money_ready_verdict.py` - alias resolution in `_intrabar_truth_map()`
- `tools/merge_model_picks.py` - class gate on every merged pick
- `updates/2026-12-15-db-verification-meme-alias-merge-gate.md` - this doc

Scratch scripts used for the checks are in `diag/` and are not committed as tooling.
