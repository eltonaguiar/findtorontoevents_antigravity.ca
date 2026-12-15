# 2026-12-15 — Fix invalid PHP regex delimiters in streamer creator_id checks (#2290)

## Broken
Merged PR #2374 added `preg_match('^[A-Za-z0-9_-]{1,64}$', $creator_id)` in
`update_streamer_last_seen.php` and `batch_update_streamer_last_seen.php`.
PHP requires regex delimiters, so the pattern is invalid and `preg_match()`
returns false. The negated check then rejected every creator_id, including
valid ids like `wtfpreston-1`.

## Changed
- Use `preg_match('/^[A-Za-z0-9_-]{1,64}$/', $creator_id)` in both PHP files.

## Remaining for #2290
- Delete the 32 existing SQL-injection probe rows in `streamer_last_seen`
  (and matching `streamer_check_log` rows) on the live database.
- Stop the public read endpoints from serving payload rows.
- Owner decision: should the write endpoint require auth?

## Verified
- Diff checked; the changed pattern uses `/.../` delimiters and matches
  allowed ids while rejecting probe payloads. PHP is not installed on this
  host, so no local runtime PHP test was run; the deploy path is PR #2378.
