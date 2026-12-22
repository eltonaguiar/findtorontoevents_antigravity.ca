# torontoevent-rapid-validation: create the directory instead of dying at line 2

## What was broken

Run `50920283309` (2026-12-21T23:00Z, `gx10-arm64-linux`), step
`Write *** DB config for rapid_validation`:

```
/home/eaguiar2015/runner-b/_work/_temp/b5b36061-....sh: line 2: rapid_validation/api/db_config.php: No such file or directory
##[error]Process completed with exit code 1.
```

`rapid_validation/api/` exists at HEAD and contains `rapid_signal_engine.php` and
`run_validation.php`. It was absent from that runner's workspace.

## Which failure class this is

The reused-workspace class: `actions/checkout` exits 0 and the tree is short tracked paths. This
is the 5th instance and one of 8 catalogued in `WORK_SPLIT_2026-12-22.md`; all eight are on gx10
runners and none on a GitHub-hosted runner, which rules out a repo-code cause. The underlying
mechanism is still unresolved (three candidates tested, all excluded or retracted), so this PR
does not pretend to fix it.

## Why a repo change is still right here

The step redirects a PHP file into a directory. It never needed that directory to pre-exist —
`cat >` would create the file anywhere its parent exists. So the workflow was relying on a
property of the checkout rather than asserting it. Creating the parent costs one `mkdir -p`,
turns a hard failure into a visible warning, and keeps the deploy working on a half-materialised
tree.

The `::warning title=incomplete checkout::` line is the part that matters operationally: it
records that a runner handed back a short tree, at the moment it happens, in the run's own
annotations. That is the same evidence #2547 collects, without needing anyone to read a log.

## Verification

Both paths, in a scratch directory:

| case | result |
|---|---|
| `rapid_validation/api/` absent (the real failure) | warns, creates it, writes `db_config.php`, exit 0 |
| `rapid_validation/api/` present with the two tracked PHP files | no warning, writes `db_config.php`, **the two existing files are untouched** |

- YAML parses; step order unchanged.
- CRLF preserved, zero bare LF bytes.

## Scope note

`torontoevent-rapid-validation` was the last RED in my two thirds without a fix. The other six
REDs in those slices are guards/floors firing correctly, upstream faults, or already fixed; none
of them should be "fixed" by loosening an assertion.
