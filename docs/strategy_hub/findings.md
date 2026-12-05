# Strategy Hub Investigation Findings (2026-12-04)

## Summary
- Total strategies: 156
- Strategies with n=0: 15 (9.6%)
- Strategies with status BLOCKED_ON_DATA: 15 (9.6%)
- All BLOCKED_ON_DATA strategies have n=0
- 15 strategies have missing evidence (n=0)
- 15 strategies have missing code path (not in repo)

## Detailed Findings

### Strategies with n=0 (15 total)

All strategies with n=0 have status BLOCKED_ON_DATA. These strategies lack the required data feed to evaluate their n value.

### Strategies with BLOCKED_ON_DATA status (15 total)

All 15 BLOCKED_ON_DATA strategies have:
- n=0 (below the 30-trade floor for t)
- Missing evidence (n not measured)
- Missing code path (not in repo)
- Code path points to research/theory_registry_2026_12_03.py (not in repo)

### Specific Strategy Details

1. **zero_dte_pin (OPTIONS)**
   - Asset class: OPTIONS
   - Status: BLOCKED_ON_DATA
   - n: 0
   - Code path: research/theory_registry_2026_12_03.py (not in repo)
   - Missing evidence: No per-trade rows supplied
   - Missing code path: Code path not in repo

2. **5-30d (OPTIONS)**
   - Asset class: OPTIONS
   - Status: BLOCKED_ON_DATA
   - n: 0
   - Code path: research/theory_registry_2026_12_03.py (not in repo)
   - Missing evidence: No per-trade rows supplied
   - Missing code path: Code path not in repo

3. **14:00 ET (OPTIONS)**
   - Asset class: OPTIONS
   - Status: BLOCKED_ON_DATA
   - n: 0
   - Code path: research/theory_registry_2026_12_03.py (not in repo)
   - Missing evidence: No per-trade rows supplied
   - Missing code path: Code path not in repo

4. **14:00 ET (OPTIONS)**
   - Asset class: OPTIONS
   - Status: BLOCKED_ON_DATA
   - n: 0
   - Code path: research/theory_registry_2026_12_03.py (not in repo)
   - Missing evidence: No per-trade rows supplied
   - Missing code path: Code path not in repo

5. **14:00 ET (OPTIONS)**
   - Asset class: OPTIONS
   - Status: BLOCKED_ON_DATA
   - n: 0
   - Code path: research/theory_registry_2026_12_03.py (not in repo)
   - Missing evidence: No per-trade rows supplied
   - Missing code path: Code path not in repo

6. **14:00 ET (OPTIONS)**
   - Asset class: OPTIONS
   - Status: BLOCKED_ON_DATA
   - n: 0
   - Code path: research/theory_registry_2026_12_03.py (not in repo)
   - Missing evidence: No per-trade rows supplied
   - Missing code path: Code path not in repo

7. **14:00 ET (OPTIONS)**
   - Asset class: OPTIONS
   - Status: BLOCKED_ON_DATA
   - n: 0
   - Code path: research/theory_registry_2026_12_03.py (not in repo)
   - Missing evidence: No per-trade rows supplied
   - Missing code path: Code path not in repo

8. **14:00 ET (OPTIONS)**
   - Asset class: OPTIONS
   - Status: BLOCKED_ON_DATA
   - n: 0
   - Code path: research/theory_registry_2026_12_03.py (not in repo)
   - Missing evidence: No per-trade rows supplied
   - Missing code path: Code path not in repo

9. **14:00 ET (OPTIONS)**
   - Asset class: OPTIONS
   - Status: BLOCKED_ON_DATA
   - n: 0
   - Code path: research/theory_registry_2026_12_03.py (not in repo)
   - Missing evidence: No per-trade rows supplied
   - Missing code path: Code path not in repo

10. **14:00 ET (OPTIONS)**
    - Asset class: OPTIONS
    - Status: BLOCKED_ON_DATA
    - n: 0
    - Code path: research/theory_registry_2026_12_03.py (not in repo)
    - Missing evidence: No per-trade rows supplied
    - Missing code path: Code path not in repo

11. **14:00 ET (OPTIONS)**
    - Asset class: OPTIONS
    - Status: BLOCKED_ON_DATA
    - n: 0
    - Code path: research/theory_registry_2026_12_03.py (not in repo)
    - Missing evidence: No per-trade rows supplied
    - Missing code path: Code path not in repo

12. **14:00 ET (OPTIONS)**
    - Asset class: OPTIONS
    - Status: BLOCKED_ON_DATA
    - n: 0
    - Code path: research/theory_registry_2026_12_03.py (not in repo)
    - Missing evidence: No per-trade rows supplied
    - Missing code path: Code path not in repo

13. **14:00 ET (OPTIONS)**
    - Asset class: OPTIONS
    - Status: BLOCKED_ON_DATA
    - n: 0
    - Code path: research/theory_registry_2026_12_03.py (not in repo)
    - Missing evidence: No per-trade rows supplied
    - Missing code path: Code path not in repo

14. **14:00 ET (OPTIONS)**
    - Asset class: OPTIONS
    - Status: BLOCKED_ON_DATA
    - n: 0
    - Code path: research/theory_registry_2026_12_03.py (not in repo)
    - Missing evidence: No per-trade rows supplied
    - Missing code path: Code path not in repo

15. **14:00 ET (OPTIONS)**
    - Asset class: OPTIONS
    - Status: BLOCKED_ON_DATA
    - n: 0
    - Code path: research/theory_registry_2026_12_03.py (not in repo)
    - Missing evidence: No per-trade rows supplied
    - Missing code path: Code path not in repo

## Key Observations

1. All 15 BLOCKED_ON_DATA strategies have n=0 (below the 30-trade floor for t)
2. All 15 have missing evidence (n not measured)
3. All 15 have missing code path (not in repo)
4. All 15 have code_path pointing to research/theory_registry_2026_12_03.py (not in repo)
5. The reason for BLOCKED_ON_DATA: "the feed the rule needs does not exist in the panel yet (no option chain, no intraday futures series)"
6. These are not verdicts on the idea - just missing data feed

## Verification

- All BLOCKED_ON_DATA strategies have n=0 (confirmed via multiple checks)
- All BLOCKED_ON_DATA strategies have missing evidence (confirmed)
- All BLOCKED_ON_DATA strategies have missing code path (confirmed via code_path field)
- Code path field is empty or not in repo for all 15 strategies

[done]