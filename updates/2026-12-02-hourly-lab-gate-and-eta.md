# Hourly lab: explicit CANDIDATE gate + time-to-verdict clock (2026-12-02)

## What was missing

The scorecard only said *INSUFFICIENT* below 30 closes. That is honest, but it
hides the question a reader actually has before data accumulates: **what would it
take for this bucket to be called a CANDIDATE?** A bucket that cannot reach that
number under its own tp/sl geometry is a known dead end, and one that can is not
a search for a friendly threshold after the fact.

It also gave no answer to *when* 30 closes would arrive, so "come back in a few
days" was the best an operator could do.

## What changed

`tools/hourly_multi_edge_lab.py`:

- `_gate_for(picks, class, book)` computes, per `book|family|class` bucket, from
  the picks' own booked tp/sl:
  - `breakeven_wr_pct = (sl_pct + cost_pct) / (tp_pct + sl_pct)` — the hit rate
    needed **after** the round-trip cost (`COST_BP`: EQUITY 10 bp, CRYPTO 20 bp,
    FOREX 4 bp), so a bucket below it cannot be a candidate however many picks
    accumulate;
  - `mean_net_pct_above = 0` (the verdict rule requires mean > 0) and
    `mean_net_pct_for_t2 = 2·sd/√30` using a win/loss two-point sd model
    `sd = (tp+sl)·√(WR(1−WR))` at exactly 30 closes.
- `_eta_hours()` and a `time_to_verdict` block per bucket: closed count, pending
  count, scheduled closes in the next 24 h, `closes_per_h`, and hours to the
  30-close gate.
  - Every pick has a **guaranteed** exit at `opened_at + max_hold_h`, so the
    schedule is a lower bound on the clock — TP/SL can only pull closes forward.
  - Throughput is **picks per cron cycle** (the cron is hourly), not
    picks-per-hour-since-the-newest-cohort: a 10-minute-old burst of 2 picks must
    not read as 4/h. A tail the pending pipeline cannot supply is filled at that
    emission rate rather than assumed to be infinite.
- Markdown gained two sections — "Gate before data" and "Time to verdict" — and
  the console output prints one `gate` and one `clock` line per bucket.
- `performance.json` carries `gate` and `time_to_verdict`, so the numbers are
  machine-readable, not just prose.

No change to the decision rule itself (`_verdict`): 30 closes, mean ≤ 0 ⇒ RETIRE,
mean > 0 and t ≥ 2 ⇒ CANDIDATE, else WATCH. The gate only publishes the bar in
advance.

## Verified

- `python3 -m pytest tests/test_hourly_lab_scorecard.py
  tests/test_hourly_lab_resolver.py tests/test_hourly_lab_netting.py
  tests/test_hourly_lab_coms.py tests/test_hourly_lab_coms_standard.py -q`
  → **52 passed** (2 new tests: `test_gate_states_required_wr_and_mean_including_costs`,
  `test_time_to_verdict_uses_the_guaranteed_hold_clock`).
- Live snapshot 2026-12-02T19:46Z, 62 picks / 61 open / 1 closed:
  - g2 pattern×CRYPTO must clear **WR > 42.5%** and mean net > 0 (t≥2 ≈ +0.395%);
    g1 pattern×CRYPTO would need **WR > 75.3%** — the dead end the geometry fix
    was for, now visible before the data.
  - g2 buckets show 19.8–34.8 h to 30 closes at their observed throughput.
- COMS republished: `notes/buffy-hourly-lab-performance-2026-12-02` (4936 chars).

## Limits

- The t≥2 mean figure is a two-point-model estimate, not a forecast; realised sd
  will differ, and the sd of a 30-pick correlated sample is understated.
- ETA assumes emission continues at the observed picks/cycle. If a bucket stops
  emitting (retirement, a class closing at the weekend), the clock stops too —
  the number is a projection, never a promise.
- Paper only. No orders, no capital, `money_ready: false`.
