# COMS handoff — findings, methodology, and how picks will be made

**2026-12-08 · `fix/consult-multi-key-repair` · PAPER ONLY — no orders, no capital**

## 1. Findings so far

**The 21-bar horizon is retired as a promotion candidate, not deleted.** On one
shared 808-name universe the same k=10/hold=63 cell scores clustered t **5.45**
(21-bar) against **7.08** (63-bar) and **6.22** (126-bar); the 21-bar column is the
minimum in all 8 signal×breadth rows on both t and mean. The registered clocks
(H-323, H-324) keep running untouched, because their criterion was frozen before
the result was known and a post-hoc edit would be exactly what M-107 forbids.

**The replacement now has its own test: H-325.** `resid, lookback 63, k=10, hold 63,
SPY>200-bar gate` — t **7.59**, mean **5.60%**, n 2790, 279 clusters on the 808-name
universe, against 5.68 / 4.04% for the same rule at a 21-bar lookback on **identical
month-ends and gate days**. It is filed as a paired differential against H-324 and
must beat it forward on the same month-ends or it is killed.

**Coverage moved without moving any verdict.** Priced constituents 774 → **821**
(median monthly coverage 73.8% → **81.9%**, worst month 56.1% → **61.6%**). No spec
changed class: `lb21` 1.69 / 2.14 (UNIVERSE_DEPENDENT), `lb63` 3.32 / 4.58,
`lb126` 3.63 / 5.29 (HOLDS_ON_PIT_UNIVERSE).

**Three separate data faults were fixed, each one a false "delisted" verdict:**

| fault | example | fix |
|---|---|---|
| vendor symbol collision | `BK` → Canadian Banc Corp (TSX), `MMC` → Mitre Mining (ASX) | explicit alias table → `BNY`, `MRSH`, `GAP`, `GL` |
| stale pre-keyed verdicts | 276 records with no `source` field | `--stale-failed N`, triaged by `classify_stale_failures.py` |
| quota spent on dead names | `15/40 (0 OK)` for five hours | one request per empty answer + settled answers skipped |

**The stale backlog is mostly genuinely dead lines, not collisions.** Of 263
records: 16 carry a bankruptcy suffix, 45 left the index before 2000, 5 are dotted
class shares, 197 have no local explanation and need one keyed request each. Unlike
BK/MMC, names like JCP, HNZ, XL, LLTC and MYL are acquisitions or liquidations
whose series really ended — the old "delisted" verdict was right for the wrong
reason.

**Quota reality:** Tiingo Starter is 50 requests/hour, 1,000/day, 500 unique
symbols/month. The fetcher used to spend ~3 requests per dead name (retrying a
valid empty CSV) and re-asked already-answered names every hour. Both are fixed;
the backlog now drains at up to ~50 names/hour. A GitHub Actions job
(`qa-market-validation`, hourly at :13) also uses `secrets.TIINGO_API_KEY`; whether
it is the same token cannot be read from here, and if it is, that is a capacity
problem only the operator can fix.

## 2. Methodology — the rules I am working under

1. **Pre-register before measuring (M-107).** A rule's universe, cost, gate, clock
   and kill criteria are frozen before the first forward observation. Cells found
   by a sweep are labelled `POST_HOC_SURVIVOR` and can never be cited as ex-ante.
2. **Same-universe comparisons only.** Every horizon claim is re-run on one shared
   name set (808, now 821) with the same 64 cells; an artefact a registered
   hypothesis cites is never overwritten (separate `--lookback`/`--tag` files).
3. **Paired, not absolute.** A variant is judged against its sibling on identical
   month-ends, never against zero. H-325 vs H-324 is the template.
4. **Coverage is measured, not assumed.** Every delisting-bias claim carries the
   median/worst-month coverage and the count of unpriced ex-members.
5. **A missing price is not a fact until the vendor is asked properly** — collision
   check first (alias table), then the keyed answer, and a `FAILED` only with
   `source` recorded.
6. **Differential attribution.** When two mechanisms move together (residual and
   regime gate), the entry states which one carries the mean and which the t-stat.
7. **Everything is verified by code**: idempotent filers, unit tests for each new
   path, and exit statuses inspected rather than summarised.

## 3. How picks will be made

Picks come **only** from a pre-registered clock, and only as a mechanical reading of
that clock. There is no discretionary pick and no "best idea" list.

**Eligible clocks:** H-323 (`ret`, k=10, hold 63), H-324 (`resid` + SPY gate, k=10,
hold 63, lb21), H-325 (`resid` + SPY gate, k=10, hold 63, lb63). H-317…H-322 remain
single/two-name frontier clocks and are not used for a top-10 book.

**The cycle, once per month:**

1. **Month-end (last trading bar, next: 2026-12-31).** Take index membership in
   force that day. Drop names with <65 bars of history or no price inside their
   membership window. Apply the alias table before asking for a price.
2. **Coverage gate.** If the priced share of that month's members is below 90%, the
   month is recorded `UNTESTED_MONTH` and **no pick is emitted** — a partial book is
   a different rule, not a noisy version of this one.
3. **Rank and select.** Score each eligible name exactly as registered (`ret` = 63-bar
   return for H-323; `resid` = 63-bar return minus beta×market for H-324; the same
   on a 63-bar ranking window for H-325). Take the top 10 per book. H-324 and H-325
   only act when SPY closes above its 200-bar average that day.
4. **Record the pick before the outcome exists.** `reports/forward/picks/<date>.json`:
   rule id, symbol, entry date (next bar's open), exit date (+63 trading bars), basis
   price, cost 10 bps round trip, status `SHADOW`.
5. **Sizing.** Equal weight 1/10 inside a book. A name held by more than one book is
   **one** position at the largest single weight — books are not summed.
6. **Exit and score.** Time exit only, at the close 63 bars later. Scored by code:
   raw t, clustered t over entry months, PF, and the H-325-vs-H-324 paired
   differential. Nothing is scored by eye.

**Promotion ladder — no step is skippable:**

| stage | requirement | what it authorises |
|---|---|---|
| `SHADOW` | clock registered, month-end recorded | tracking only |
| `PAPER` | ≥24 forward entry months, both t legs ≥ 2.69, PF ≥ 0.8, differential satisfied | paper portfolio accounting |
| `LIVE` | operator decision, separate authorisation, a broker integration that does not exist here | nothing today |

**First possible PASS decision:** the first eligible month-end is 2026-12-31, and 24
entry-month clusters cannot exist before roughly **2028-12**. Until then every clock
reads `UNTESTED`, and that is the honest state — not a placeholder.

**Kill conditions** are already in the registry: mean net ≤ 0, clustered or raw
t < 2.69, PF < 0.8, fewer than 24 forward entry months in 36 months (data gap →
`UNTESTED`, never a pass), and for H-325 specifically, failing to beat H-324 on
identical month-ends.

**What this means concretely:** there are **zero picks today**, and none can exist
before 2026-12-31. Everything above is the machinery that decides what the first one
will be and how it will be judged.
