# battleground FTP deploy: skip unchanged files by sha256 — #1899

**Date:** 2026-12-10. Supersedes the approach in #2049, which could never skip anything (see below).

## Cost being removed

The deploy re-sent `battleground/` (`index.html`, `app.js`, `data/*.json`) to both hosts on every run regardless of change — the ~10 MB per run
(20 MB across two hosts) that #1899 records.

## Why #2049 does not work

It writes the manifest with `STOR .ftp_manifest.json` while `cwd` is `battleground/data`, and reads it with `RETR .ftp_manifest.json` while `cwd`
is the **site root**. The file is therefore never found, `remote_manifest` stays `{}`, `sha256_ok` is always `False`, and the skip branch is
unreachable — it uploads exactly what it uploaded before, plus a manifest round-trip. It also replaced the 3-attempt retry loop with a single
`sys.exit(1)`.

## What this does instead

- Reads and writes the manifest in **one** place: `cwd(BASE_DIR)` then relative `.ftp_manifest.json`, so the path cannot diverge from the write.
- Skips on **sha256 of the local file** matching the recorded hash — not on size, which cannot distinguish an edit of equal length.
- Keeps the original **3-attempt / 10 s-backoff retry loop** untouched.
- Persists the manifest only after all uploads in that attempt succeed, via `.tmp` + rename, so a failed run cannot record files it never sent.
- Falls back to uploading everything when the manifest is missing, unreadable or corrupt — failure to read means "no information", never "unchanged".
- Emits `N unchanged` plus a `::warning` summary so a run that skips nothing is visible rather than silent.

## Verification — executed, not just parsed

Both heredoc bodies were run against a stub `ftplib.FTP` backed by a real temp directory:

| run | result |
|---|---|
| cold (no manifest) | uploaded 4/4, `manifest written: 4 entries, 0 unchanged` |
| unchanged | `skipped` all 4, `4 unchanged`, warning emitted, manifest re-written |
| one file edited | uploaded **only** `data/b.json`, `3 unchanged` |

Same three cases repeated for the `.net` block (absolute `/battleground` paths): cold uploads 3/3, second run skips 3/3.

The stub exercises the real code path — `retrbinary`, `storbinary`, `cwd`, `delete`, `rename` — so the manifest round-trip is proven rather than
assumed. `yaml.safe_load` parses the workflow and both heredocs `compile()` as the shell sees them.

## Residual risk

If a file's content is unchanged but the remote copy was corrupted or deleted, the manifest still says "unchanged" and it is not re-sent. That is
the trade for skipping; the `Verify URLs` step downstream still fetches the deployed pages, which is the check that would catch a missing file.
