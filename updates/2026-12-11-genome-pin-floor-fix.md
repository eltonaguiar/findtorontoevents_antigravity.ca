# Fix fleet pin-floor violations in genome-price-integrity-guard (2026-12-11)

## What was broken
The fleet-wide ratchet test \	ests/test_action_pin_baseline.py\ (run by the
actionlint suite) failed on \genome-price-integrity-guard.yml\:

- \ctions/checkout@v4\ — floor is v7
- \ctions/setup-python@v5\ — floor is v7
- \ctions/upload-artifact@v4\ — floor is v6

The workflow was added earlier today and never pinned to the current fleet
major versions. Because the ratchet test is required on every PR, this
blocked not only this workflow but every open PR in the repo.

## What changed
\.github/workflows/genome-price-integrity-guard.yml\:
- \ctions/checkout@v4\ -> \@v7\
- \ctions/setup-python@v5\ -> \@v7\
- \ctions/upload-artifact@v4\ -> \@v6\

## How it was verified
- Ran the test's own parsing/floor logic against every workflow: zero violations.
- Confirmed no other workflow in the repo violates the floor.
