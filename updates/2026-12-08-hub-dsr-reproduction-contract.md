# Hub DSR reproduction test: assert the contract, not a frozen row count

**Date:** 2026-12-08
**Test:** `tests/test_hub_dsr_remint.py::test_published_hub_reproduces_from_its_own_ledger`
**Symptom:** CI Tests red on every code push with `AssertionError: 224` (line 115).

## What was wrong

That assertion was `assert published == 220, published`, added by #1565 with the
claim that BD-02/04/08/10 would stop publishing a DSR because their declared
feed is not in the panel. The hub's generator does not implement that claim:
`apply_code_links()` says a row with trades is measured and "the ledger outranks
the registry note", so those four rows keep their committed ledgers and their
published DSRs. A regeneration on 2026-12-08 (hub `generated_at`
`2026-12-08T12:15:39Z`, commit `16729f316`) therefore produced 224 rows that
publish a DSR, and the test has failed on every commit since.

The hub itself was not stale. Every one of the 224 published `evidence.dsr`
values reproduced from the trades printed beside it (0 residual), and every
one declared a `dsr_n` equal to that ledger's trade count. Re-minting would have
been a no-op; the expectation was the wrong side.

An interim commit (`4ad206e87`) relaxed the pin to `published in (220, 224)`.
That still prints a bare integer when it fails, and it hard-codes the observed
failure value instead of the property under test. This change replaces it.

## What changed

The count pin is gone. The test now asserts the contract in both
directions and names the rows that break it:

- every measurable ledger mints a DSR (a row may not hide a computable value);
- every published `dsr_n` equals the numeric trade count beside it;
- every published `dsr` equals the DSR recomputed from that ledger (2e-4);
- at least one row publishes, so the reproduction check cannot pass vacuously.

Each failure message carries `(id, published, recomputed)` or
`(id, dsr_n, len(trades))` for the offending rows instead of a bare integer.

## Verification

- `python -m pytest tests/test_hub_dsr_remint.py -q` -> `5 passed`.
- Injected-fault checks (monkeypatched payload) produced:
  `1 published evidence.dsr value(s) declare a dsr_n that differs ... [('CR-01', 110, 109)]`,
  `1 row(s) carry a ledger that supports a DSR but publish none ... [('CR-07', 0.0048, 81, 237)]`,
  `2 of 224 published evidence.dsr value(s) do not reproduce ... [('CR-02', 0.2128, 0.0128), ('CR-10', 0.2, 0.0)]`.
- Hub/dsr test set (15 files): 187 passed; the only failures are
  `tests/test_hub_qol_navigator_sidecar.py` node-subprocess failures
  (`WinError 5`) that are host-specific and unrelated.

No hub artifact was regenerated and no ledger was deleted or suppressed.
