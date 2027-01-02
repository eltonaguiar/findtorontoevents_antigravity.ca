# Redact published 50webs DB password literals from prose; guard prose extensions

2026-12-29 · Orca card Home-228 (agent-side half of Orca item 1) · PR branch `fix/redact-prose-db-passwords`

## What was broken

The legacy 50webs MySQL password family (`<service>` + the shared weak suffix) was
documented in plain text across prose files on `main`, not just in code:

```
$ git grep -nE "[A-Za-z_]+1234560" origin/main -- '*.txt' '*.md' '*.MD' '*.html' | wc -l
141
$ git grep -lE "[A-Za-z_]+1234560" origin/main -- '*.txt' '*.md' '*.MD' '*.html' | wc -l
31
```

Largest offenders (by line count): `groksstuff.txt` (79), `reports/transcript_scan_20260525_055154.md` (10),
`HANDOFF_CLAUDE_CLI_2026-06-03.md` (9), `docs/DB_CREDENTIALS_MIGRATION_2026-06-02.md` (6),
`updates/2026-05-23-fc-db-restore-after-repo-migration.md` (4),
`updates/2026-06-02-eagle6-and-eagle4-5-guide-db-doc.md` (3), `funds_db_profile.md` (3).

The PR leak guard (`.github/workflows/db-password-leak-guard.yml`) only diffed
`*.py *.sh *.yml *.yaml`, so a PR pasting a credential into a `.md` would pass green.

## What changed

1. **Redaction.** Every match of the `[A-Za-z_]+1234560` family in `.txt/.md/.MD/.html`
   files was replaced with `<REDACTED-see-secret-rotation>`. 150 occurrences in 31 files
   (141 lines; some lines carry two literals). Surrounding prose is unchanged, so each
   line still documents what it documented. Values are not reproduced here.
2. **Guard extension.** `db-password-leak-guard.yml` now also triggers on and diffs
   `*.md *.MD *.txt *.html` (added lines only, as before). The `DB_PASSWORDS_JSON`
   secret-based pattern and the weak-suffix fallback are unchanged.
3. **Test.** `tests/test_db_password_leak_guard_workflow.py` pins the diff-scan extension list,
   the PR path triggers, and the unchanged fallback, then *executes* the step's own
   `run:` body against throwaway git repos: a clean PR passes, a planted fake credential
   in each prose extension (and in a `.py`) fails with the guard's redacted message, and a
   pre-existing leak does not trip the gate.

## Verification

```
$ git grep -nE "[A-Za-z_]+1234560" -- '*.txt' '*.md' '*.MD' '*.html' | wc -l
0
$ git grep -lE "[A-Za-z_]+1234560" | wc -l
0
$ python -m pytest tests/test_db_password_leak_guard_workflow.py -q
13 passed
$ actionlint .github/workflows/db-password-leak-guard.yml
(clean)
```

The executed tests were also shown to fail when the diff-scan extension list is
reverted to the old four code extensions (5 failed), so they catch the regression
they exist for.

## What remains (owner-only)

- Rotate the 50webs MySQL passwords in cPanel and update `DB_PASSWORDS_JSON` /
  `~/dbpasses.txt`. The git history still contains the old values; rotation is the fix,
  redaction only removes the easy copies.
