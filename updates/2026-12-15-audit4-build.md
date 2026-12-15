# audit4 build tool: audit4_data.json + sections 10/11 + excess-DSR banner (PR only, no deploy)

**2026-12-15 03:30Z** · repo `eltonaguiar/findtorontoevents_antigravity.ca` · branch
`feat/audit4-build` · no deploy (PR only).

## What changed

- New `tools/audit4_build.py` (stdlib only, no hard-coded numbers). Reads
  `audit3_ledger.json` (audit3.v1, 2026-12-15 00:53Z), `audit_surface_truth.json`,
  `intrabar_truth_by_class.json`, `strategy_perf_by_class.json`, plus two snapshots
  (`audit4_forward_slots.json` = OVERALL Section 2 / `risk_product_forward_etf_xsmom.jsonl`;
  `audit4_measurement_state.json` = OVERALL Section 4 R1-R6) and writes:
  - `audit_dashboard/data/audit4_data.json` — schema `audit4.data.v1`, one row per class
    (10 classes) with `n`, `pf`, `pf_population` (audit3 / policy-clean / intrabar), `dsr_excess`
    (= audit3 ledger `dsr_local`, with trial count), `verdict`, `benchmark` (hold net, alpha,
    95% CI, beta_dominant), plus the full `populations` breakdown, `forward_slots`,
    `measurement_state`, `links`, `dsr_rule`, `rebuild_trigger`. Non-finite floats are turned into
    null and `allow_nan=False` makes the write fail if any survive.
  - `audit_dashboard/audit4.html` — refreshes three marker blocks in place
    (`AUDIT4-BUILD:BANNER`, `S02`, `SECTIONS`), rewrites the `/audit3` columns of the existing
    section 02 table from the current ledger, and updates the snapshot dates. Running it twice
    produces byte-identical output (verified: sha256 prefix fb99d7a2e7ce both runs).
- Section 02 current audit3.v1 numbers now on the page (from the ledger, 2026-12-15 00:53Z):
  CRYPTO 0.815/7,903 · EQUITY 1.041/1,003 · ETF 1.013/599 · FOREX 0.443/261 · BOND 0.578/37 ·
  COMMODITY 0.278/20 · FUTURES 2.380/5 (3-dp as the table prints; the message's 0.82/7,903 etc.
  are the same values rounded to 2 dp). A generated table under section 02 carries the
  headline population, dsr_excess, verdict and alpha-vs-hold 95% CI for all 10 classes.
- New section **10 — FORWARD SLOTS**: slot 4 etf_xsmom (weekly, 1 mark 2026-12-14, next
  2026-12-21 04:37 UTC, frozen gate, NO PROMOTION status) and slot 5 crypto_funding_carry
  (monthly, 0 marks, next 2027-01-15, gate benchmark = cash).
- New section **11 — MEASUREMENT STATE**: R1-R6 from OVERALL Section 4 with owner/status/due.
- **DSR-on-excess rule banner** after the stamp: DSR gates use EXCESS returns vs benchmark,
  raw-return DSR no longer gates (R4, adopted 2026-12-15); thresholds read from the ledger
  conventions (0.95).
- **Links**: Trading Edge Tracker (OVERALL), Per-Asset-Class Plan Tracker, the Marginal-Profit
  Plan action-plan doc, /audit/, /audit3/, page source and build tool.
- Rebuild trigger printed from data: "A1+A2 land or audit3 makes all 10 classes non-empty" —
  current audit3 classes non-empty = 7/10, so all-10 is false.
- New `tests/test_audit4_build.py` (5 checks): builder `--check` exits 0; 10 class rows with all
  required fields and audit3 numbers equal to the ledger; no NaN/inf in the JSON; deploy guard
  markers ('The Challenger Ledger', '0 proven', '<table'), no raw `>inf<`/`NaN`, balanced
  `<script>`, sections 10/11, banner, links and "95% CI" labels present.

## QA

- `python tools/audit4_build.py` -> exit 0; QA checks (10 rows, finite JSON, guard markers, no
  inf/NaN, balanced script tags) pass; second run identical.
- Existing inline script extracted and syntax-checked with node: "js syntax ok" (no JS added).
- Deploy guards from `.github/workflows/audit4-page.yml` unchanged; the workflow only fires on
  push to main touching `audit4.html`, so this PR does not deploy anything.

## Not done (explicit)

- No deploy, no merge; no edits to `audit4_challenger_round2.json` or other sections.
- Sections 01 and 03-09 left as static text; the real rebuild waits for the trigger (A1+A2 land
  or audit3 covers all 10 classes).

## Addendum 2026-12-15 — anti-slop rules (COMS AUDIT4_ANTI_SLOP_2026-12-15T0240Z)

All 15 rules are baked into the build and QA rather than written as prose:

1. Numbers come from inputs -> `audit4_data.json` -> page. Every class row carries
   `verdict_source_file` + `verdict_source_generated_at`; every table has `data-src="audit4_data.json"`;
   `sources{}` stamps each input file with its own `generated_at`/`as_of`.
2. Claims table (section 12, 14 rows): claim | metric + n | benchmark | gate | source_file |
   date | replication (agents) | falsifier | label.
3. Canonical taxonomy only in generated blocks: PROVEN / FORWARD / NOT_PROVEN / KILLED / PARKED /
   INSUFFICIENT_DATA. Raw ledger words are kept only in `raw_verdict` and the ledger source JSON.
   QA rejects `promising`, `robust`, `exciting`, `amazing`, `guaranteed` anywhere on the page and
   raw verdict tokens in generated blocks.
4. Honest-denominator masthead (new block after the stamp): 0 of 10 PROVEN; audit3 covers 7 of 10;
   0 PROVEN cells of 65 tested (384 total); 9,828 of 17,896 closed picks scored (54.9%);
   2 slots, 1 forward mark — all read from the ledger summary/coverage.
5. Labels: class rows `exploratory`; slots `preregistered`; burned-window note in the masthead.
6. Dated corrections log (section 13) from `audit4_corrections.json` (3 entries).
7. Falsifiers visible: parsed from the page's section 09 table (not re-typed) and shown per claim.
8. Independent-replication column names the agents (hermes; API worker; KILOCODE; Grok; local
   worker) from `audit4_replications.json`.
9. Section 14 REPRODUCE: commands and raw.githubusercontent.com links for all 9 JSON files.
10. No free text rendered unchecked: builder whitelists structured fields, escapes all text,
    clips long free text to 160-420 chars; QA checks generated blocks for banned wording and raw
    verdict tokens.
11. Units + n in every metric-table header (n picks / PF ratio / % per trade / bp / marks /
    probability; 95% CI labelled); QA fails a generated metric table missing n or a unit token.
12. "What this page is not" + per-source freshness table with generated_at (stale stamp).
13. Plain short sentences; no flourish.
14. No gauges or decorative charts added.
15. `audit4_data.json` is machine-readable and carries `data_dictionary` (field -> desc, units,
    source_file) plus `sources`, `reproduce`, `taxonomy`.

Inputs added: `audit_dashboard/data/audit4_replications.json`, `audit4_corrections.json`;
`audit4_forward_slots.json` gained `benchmark`, `label` (preregistered) and `taxonomy`.

QA: `python tools/audit4_build.py` exits 0 (QA gate inside the builder). The page is byte-identical
on rerun; the data file differs only in its `generated_at_utc` stamp. `pytest tests/test_audit4_build.py -q`
-> 8 passed.
