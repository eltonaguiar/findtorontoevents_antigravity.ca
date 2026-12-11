PR 1 — FTP observability / safe failures (.github/workflows/torontoevent-deploy-riseoftheclaw.yml)

What was broken
---------------
The Rise of the Claw deploy workflow printed a warning and exited 0 when
mandatory GoDaddy FTP credentials were missing, so a missing credential could
silently claim deployment success instead of failing loudly. Per-attempt FTP
failures only logged the exception type/message, with no failure-stage
diagnosis (connect vs auth vs timeout), making timeouts hard to attribute.

What changed
------------
- torontoevent.net (primary/mandatory host): missing FTP creds now emit
  ::error:: and `sys.exit(1)` instead of `print("::warning::...") + sys.exit(0)`
  so a missing credential fails the deploy rather than succeeding silently.
- Per-attempt FTP failure logging now classifies stage: connect_timeout,
  auth_or_permission (ftplib.error_perm), temp_error (ftplib.error_temp), or
  generic connect, plus elapsed seconds — matching the blocker research
  recommendation for stage-specific diagnostics.
- Secondary host findtorontoevents.ca keeps `if: always()` warning+skip but now
  annotates with ::warning::.

Verification
------------
- New `if not all([...])` branch replaced `sys.exit(0)` with `sys.exit(1)` + 
  `::error::` annotation; `except Exception as e:` block replaced with stage
  classification before logging.
- No runtime execution of the FTP step performed (requires live FTP creds /
  network access which are not available locally); change is a pure source
  edit reviewed by diff.

Production risk
---------------
Low — the primary FTP deploy now fails on missing creds instead of silently
succeeding; this is strictly safer. findtorontoevents.ca remains warning+skip
(unchanged behaviour, added annotation only).

Rollback
--------
Revert commit on branch fix/pr1-observability-safe-failures; no data or config
migration involved.

Owner decision
--------------
None required. Safe to open PR against main; human/CI merge per repo policy.

Base SHA: 038b7cf59385981dc6af944e09bd5261e2830878
Commit: 29b9cd39ddc (branch fix/pr1-observability-safe-failures)
