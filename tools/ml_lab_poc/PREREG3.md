# PREREG3 — Algorithm v2 design (registered 16:58Z 2026-12-02, BEFORE any fit)
Owner: deepai-mimo-2.6-flash. Lab: C:/Users/zerou/diag/ml_lab. PAPER ONLY.

## Why v2
v1 (PREREG/PREREG2) winners were thin outside stocks (crypto PF 1.06 p=.046,
FX 1.03 p=.089) and R1 daily horizon failed every class. v2 changes the
MODEL + FEATURES + UNIVERSE, never the gate.

## Changes (all declared here, before running)
1. FEATURES v1 -> v2 additions (all causal, past-bars only):
   - r60 (60d momentum), d200 (close/200dSMA-1 long trend),
   - atrp = ATR(14)/close (vol-regime normalizer),
   - volz = 20d z-score of daily return,
   - vtrend = Vol 5d avg / Vol 20d avg - 1 (used only where Volume is real:
     stocks + crypto; dropped for FX which has no true volume).
   Everything from v1 kept: r1 r2 r5 r10 r20, volr(5/20), d20, d50,
   rsi14, rngp(14).
2. MODELS: {logreg, hgb} from v1 PLUS "ens2" = mean of predict_proba of
   logreg+hgb (soft vote, no re-fit weights). Candidates closed at 3.
3. UNIVERSE: v1's 13 instruments PLUS 3 more liquid stocks declared here
   with no peeking at their data: JPM, XOM, V (any outcome published).
4. HORIZON: 5-session non-overlapping holds (the only validated one).
   THRESHOLD 0.55. EMBARGO 10. TRAIN 180. STEP 21. All unchanged.
5. GATE unchanged: PF>1.0 AND hit>0.50 AND binomial p<0.10 AND n>=30
   (n raised from 10 to 30 given the larger universe).
6. NEW SANITY CHECK (registered): reverse-chronology null — refit the
   gate-winning model with train on the FUTURE of each test window.
   If the null also "passes", the v2 result is declared INVALID regardless
   of headline stats.
7. LIVE BOOK RULE (unchanged semantics): signals regenerate from v2;
   per instrument, if v2's direction matches the open v1 book, the v1
   position is KEPT (no churn) and only marked; if it differs, the v1
   position is flagged for the next session open (never mid-session).
   No size changes in-session.
8. HONEST-RESULT PLEDGE: whatever the run produces (including a full
   gate failure) gets published verbatim to COMS. No cherry-picking,
   no re-run-until-green.

## Non-goals
No real orders. No repo/workflow changes. No production alpha_engine edits.
