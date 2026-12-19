# P0-2: exclude degraded-resolution rows from headline WR/PF

**What was broken:** `audit_trail/dashboard_generator.py` never read
`resolution_method=close_approx` / `_mtm` tags, so rows resolved from a
close snapshot (or mark-to-market) were pooled into headline win-rate and
profit-factor exactly like intrabar-resolved rows. The resolver audit
(`child_resolver_audit.md`) showed the resolver itself tags these rows, but
nothing downstream consumed the tag.

**What changed:** the dashboard predicate now excludes *present* degraded
tags from headline WR/PF and reports the excluded breakdown as a shadow
diff. Setting the exclusion flag to 0 restores the pre-patch predicate
byte-identically.

**Verification:** patch applies cleanly to origin/main (37c5f53a) and the
accompanying test suite passes 14/14 (`tests/test_dashboard_generator_degraded_exclusion.py`),
including validity fixtures replayed against the patched predicate.
Sandbox branch only - no push.
