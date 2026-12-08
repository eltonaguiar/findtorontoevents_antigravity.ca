# Should the 21-bar family be retired in favour of lb63/lb126?

2026-12-08 · PAPER ONLY · review only — no registry status was flipped

## Short answer

**Partly, and not the part the question implies.** The 21-bar *horizon* is the weakest at
narrow book width, but the 21-bar *mechanism* at breadth is the strongest row anyone has
measured. So: retire `lb21_top1`/`lb21_top2` as **promotion candidates**; do **not**
retire the family, and do **not** crown lb63/lb126 as the answer yet — the grid is
missing the cell that would decide it.

## 1. At fixed book width, longer lookback wins monotonically

Same universe (PIT membership), cost (10 bps), hold (63 bars), gate (clustered t ≥ 2.69):

| book | `lb21` | `lb63` | `lb126` |
|---|---|---|---|
| **k=1** | t 1.82 · mean 7.34 % | t 3.33 · 6.65 % | t 3.69 · 6.63 % |
| **k=2** | t 2.22 · 5.14 % | t 4.65 · 5.81 % | t 5.47 · 7.09 % |

At k≤2 the ordering is clean and monotone in lookback, and the 21-bar specs sit *below*
the gate. That is the evidence the retirement question rests on, and it is sound: the
edge measured on the hindsight three-name set (fixed-3 clustered t 8.92 for
`lb21_top1`) does not survive an honest universe.

## 2. At fixed horizon, breadth is what was broken

The same 64-cell sweep that produced H-323/H-324 (`reports/forward/lb21_rule_sweep.json`,
signal `ret`, no gate, hold 63):

| k | 1 | 2 | 5 | 10 |
|---|---|---|---|---|
| clustered t | 1.80 | 2.21 | 4.09 | **5.02** |
| mean per trade | 7.22 % | 5.06 % | 4.55 % | 4.16 % |

The 21-bar rank was never wrong about direction — it was one or two names wide. Widen the
book and it clears the gate without any new information; add the market residual and the
regime gate and it reaches **6.03** (H-324), which is higher than `lb63_top1` (3.33),
`lb63_top2` (4.65) and every `lb126` cell at k≤2.

Retiring "the 21-bar family" would therefore delete the single strongest measured cell in
the repo, and the only lb21 form that clears.

## 3. The comparison is missing its decisive cell

`lb63` and `lb126` were measured **only at k=1 and k=2**; `lb21` was swept across
k ∈ {1, 2, 5, 10}. So "lb63 beats lb21" is a comparison at fixed width, while "breadth
fixes lb21" is a comparison at fixed horizon — the joint grid is a partial cross.
Nobody has measured `lb63_top10` or `lb126_top10`.

That is not a technicality. If breadth is a variance argument, it should help every
horizon, in which case `lb63_top10` would beat 6.03 and the 21-bar horizon would deserve
retirement on the merits. If breadth only rescues the noisy 21-bar rank, 21 bars stays.
**The current data cannot distinguish those, and the ranking that would look strongest in
a table (`lb126_top2` t 5.47) is beaten by an unglorified lb21 cell at k=10.**

## 4. The pessimistic bound cannot referee

Every membership spec's `pessimistic_bound` (a missing constituent displaces a pick and
returns −25 % per hold) is deeply negative: means −8.7 % to −9.8 %, clustered t −4.2 to
−14.5. It fails all six specs, including the ones the gate likes, so it can discriminate
nothing about horizon.

Its real message stands, though: **every verdict in this table is an upper bound**, so
"lb63 holds" means "lb63 holds *given the coverage we have*", not "lb63 would hold in a
complete index". That is why none of these are promotable on backtest, only on their
forward clocks.

## 5. Decision

1. **Retire `lb21_top1` / `lb21_top2` as promotion candidates.** Already enforced, and
   no registry surgery is needed: `tools/forward_clock_frontier.py:pit_status()` maps
   their PIT verdict `UNIVERSE_DEPENDENT` → `promotable False`, so a forward PASS on
   them cannot be promoted. Their `status` stays `PREREGISTERED_FORWARD` because the
   clock, not a label, is the gate; flipping a status string would duplicate a rule the
   code already applies.
2. **Do not retire the 21-bar mechanism.** H-323 (k=10, t 5.02) and H-324 (resid+gate,
   t 6.03) keep their clocks. They are nested in the same trades as each other and are
   scored as one family.
3. **Do not promote lb63/lb126 as "the" horizon yet.** They are the best *measured*
   narrow-book specs, which is a weaker claim than being the best rule.
4. **Keep the widths fixed when comparing horizons** in any future table, and label it —
   the `lb21` rows in the sweep are k∈{1,2,5,10} and the `lb63`/`lb126` rows are k∈{1,2}.

## 6. What would change this verdict

Run the same 64-cell grid at `lookback` 63 and 126 (the sweep is parameterised on
`LOOKBACK`; ~15 min per lookback on this host, **not run here**). Then:

* `lb63_top10` or `lb126_top10` ≥ 6.03 → retire the 21-bar horizon outright;
* below 6.03 → the horizon claim is confounded with breadth and lb21 stays, with the
  breadth variants as its representatives.

Either outcome is more informative than retiring on a k=1/k=2 comparison.

## 7. RESOLVED (same day) — both horizons clear 6.03

The grid was run. On one shared 808-name universe, `lb63_top10` reads **t 7.08**
(resid+gate 7.59) and `lb126_top10` reads **t 6.22** (resid+gate 6.29), against
**5.45** (resid+gate 5.68) for the same cell at 21 bars. Under the rule above, the
21-bar horizon is **retired as a promotion candidate**; the family, the registry
rows and the forward clocks are not. Full comparison, the coverage-induced shift
in the registered evidence (6.03 → 5.68 as the universe went 775 → 808), and what
would overturn it: `updates/2026-12-08-lb21-horizon-retirement-verdict.md`.

PAPER ONLY.
