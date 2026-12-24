# Home-89: verify PR #2709, and a read-only listing + diff tool to check it

Date: 2026-12-24
Card: Home-89
Related: PR #2709 (`fix/db-tmp-script-reaper`), still open.

## What was asked

Before writing anything, decide whether PR #2709 already implements the work: an
FTPS-LIST existence signal plus a temp-PHP reaper. Answer three questions with
evidence. Do not ship duplicate tooling.

## Answers about #2709

### (a) Existence signal: FTPS `LIST`, never HTTP

`tools/reap_web_tmp_scripts.py:188-201` on the PR branch:

```python
def list_names(self, directory: str) -> list[str] | None:
    """Basenames in ``directory`` - one LIST, the existence signal. ..."""
    try:
        return [_basename(e) for e in self.ftp.nlst(directory)]
```

Confirmed by grep: the file imports no HTTP client at all (`urllib`, `requests`,
`http.client` absent); every mention of HTTP is prose explaining why it is not used.
Verification after a sweep is a second `LIST` (`_verify`, :305-333), and the run
summary states `signal: FTPS LIST before and after the sweep; HTTP status is not
consulted` (:423). **No defect here.** One listing per docroot also means the
`_sync_tmp` stub trap does not matter: a listing is indifferent to file contents.

### (b) Keep-list contains `_fwd_read_tmp.php`

`tools/reap_web_tmp_scripts.py:91`:

```python
KEEP = ("_fwd_read_tmp.php", "_db_read_tmp.php")
```

`_candidates()` (:227-236) appends `KEEP` to the swept names so the live endpoint is
*reported* every tick rather than silently skipped, and `_sweep_dir` (:245-249)
`continue`s past it before any delete can be considered. Its test
`test_the_forward_ingest_endpoint_is_never_deleted_but_is_reported` asserts
`"_fwd_read_tmp.php" in reap.KEEP` and that both names are listed as kept. **Safe.**

### (c) Trigger, concurrency, and can it race a sync

`.github/workflows/db-sync-tmp-reaper.yml` on the PR branch:

- `cron: '*/10 * * * *'` (line 62) plus `workflow_dispatch` (line 63).
- `group: db-sync-tmp-reaper`, `cancel-in-progress: false` (lines 71-72), with the
  comment: "Literal, not `${{ github.workflow }}-${{ github.ref }}`: this must be
  independent of the sync's group so a tick never waits for (or cancels) a 90-minute
  export." So it can and will run *during* a sync - by design.
- The guard against deleting a live run's own upload is the age floor, not
  concurrency. `tools/reap_web_tmp_scripts.py:96`
  `DEFAULT_MIN_AGE_MINUTES = 120`, enforced in `_delete_unless_young` (:260-274):

  ```python
  if age < self.min_age_s:
      self.kept.append(path)
      print("   %s: KEPT, %s old (< %s) - a deploying run may still be live" ...)
      return
  ```

  with the documented rationale at :45-48: "120 minutes is longer than every job that
  deploys one of these files (90-minute sync, 30-minute bidirectional sync, 20-minute
  forward ingest, 10-minute probe), so a run that is still in flight can never have its
  own upload deleted". An unreadable `MDTM` is kept, never deleted (:206-217).

  That is sound **for the files the rationale enumerates**. It is not sound for
  everything the sweep touches — see the next section, which is the answer to (c) that
  matters most.

### The weak spot: in `_sync_tmp`, the age floor is the ONLY guard

This is the one place where "keep-list + age guard" is weaker than it looks, which is
why it is stated at the top level rather than buried in the gap list.

`_reap_subtree` (`tools/reap_web_tmp_scripts.py:284-303`) deletes *every* `*.php`
inside a `_sync_tmp` subtree, not just the known temp names, and it applies the same
120-minute floor to all of them. So inside `_sync_tmp`:

- the **keep-list still applies** (`targets = [n for n in listed if ... and n not in
  KEEP]`, :289-291), but it only names `_fwd_read_tmp.php` and `_db_read_tmp.php`,
  neither of which `db-sync-bidirectional.yml` puts in `_sync_tmp` — so for the files
  that *are* there it excludes nothing;
- the **name list does not apply at all**: `n.endswith(".php")` makes every PHP file in
  the subtree a target, recognised name or not;
- what is left is the **age floor alone**, and it is a margin measured against
  *another workflow's* runtime.

Evidence: `db-sync-bidirectional.yml:117` (and `:169` for `torontoevent.net`) does
`mkdir -p _sync_tmp` then `mput -O $SYNC_SCRIPT_DIR *.php` into a directory that
already exists, and the rest of that job spends its time calling those very scripts
over HTTP (`:189-190`, `:235-236`, `:317-318`, `:419-420`). A file uploaded at the
start of the job is therefore young for exactly as long as the job runs.

There is a second, quieter half: after sweeping a subtree the reaper calls
`rmd(base)` (:297-302) when the listing is non-empty, so a job whose scripts were all
old enough loses the **directory** too, not just the files.

Today that is fine — the bidirectional sync completes well inside 120 minutes, and
the sync that can run 90 minutes does not put `*.php` in `_sync_tmp`. It is not a
guarantee: raise that job's timeout, add a retry loop, or stall it on a slow MySQL
import, and the sweep can delete the running job's own scripts mid-flight. The reaper
cannot detect this, because the files look old by its only criterion.

What would make it a guarantee (out of scope here, and #2709's to decide): have the
deploying job write a marker file it refreshes while it runs, or restrict
`_reap_subtree` to a name allow-list instead of `*.php`, or keep `_sync_tmp` out of
`DEFAULT_SUBTREES` and let each deployer clean up after itself.

## Verdict: do not duplicate

#2709 already provides the listing signal, a keep-list that includes the live
`_fwd_read_tmp.php`, an age guard, and a post-sweep verification listing. My first
pass wrote `tools/temp_php_reaper.py` (a list-only reaper with `--list-only` and
`--diff`); it is **removed** - two reapers is the exact duplication the card warns
about.

What survives is what a deleter structurally cannot supply:

- **`tools/remote_docroot_list.py`** - read-only FTPS listing, stdlib only, lftp
  preferred (`recls`, so a cached listing cannot report a deleted file) with a
  documented `curl -l` fallback, credentials only via env or a 0600 secrets file, and
  `complete: false` whenever any directory failed - including a client that exits 0
  with no output, because an empty docroot and a silently failed transfer are
  indistinguishable.
- **`--diff BEFORE AFTER`** - independent before/after proof that a sweep changed
  anything. Names only, no classification: the orphan rules stay in the reaper, so the
  diff cannot drift from them. Refuses (`exit 3`) when either listing is partial or the
  docroots differ.

### The one ambiguity `--diff` has to answer, and how

An emptied docroot and a listing that proved nothing are the *same payload*: zero
names in the same directory. Nothing in `remote_dir` separates them, so the diff
arbitrates on `complete` and nothing else — not the name count, not the exit code that
produced it, not the filename of the document.

The consequence is decided, not accidental: the lister marks rc 0 with no entries
`complete: false`, so a docroot that **legitimately holds zero files** cannot be
diffed either. The pair answers exit 3 ("cannot prove which") instead of reporting
every previous name as disappeared. A sweep that empties `_sync_tmp` therefore cannot
be confirmed by before/after diffing alone — it stays unproven, and saying so is the
honest answer for the one case where the evidence is genuinely absent.

Pinned by three tests: `test_emptied_docroot_and_blind_listing_are_the_same_payload`
(identical payloads, opposite verdicts, decided only by `complete`),
`test_complete_is_the_arbiter_not_exit_code_or_name_count` (a stale non-zero
`exit_code` on a complete listing is still evidence; `complete: false` with
`exit_code: 0` is still refused), and
`test_a_real_emptied_subtree_cannot_be_proven_by_this_pair` (end to end through the
lister's own document, asserting the refusal rather than a guess).

## Concrete gaps found in #2709 (reported, not fixed here)

Each was executed against the PR's own file, offline, with a stubbed FTP object.

1. **A `530` on `LIST` (not on login) exits 0 and reads as clean.**
   `list_names` (:197-203) maps `error_perm` to `self.failures` + a warning when the
   code is not 550/553; `main` (:400-428) sets `bad` only from `still_present` and an
   unreachable host. Probe: credentials present, every `LIST` refused `530` ->
   `exit code: 0`, with `cannot list (530 Permission denied)` only as `::warning`.
   Its tests pin `530` at *login* (`connect`), which does exit 1 - the post-login
   refusal is untested.
   *Proposed test:* stub `nlst` to raise `error_perm("530 Permission denied")` and
   assert `main` returns 1; a target that could not list any directory is not "clean".
2. **A missing secret exits 0.** `main` prints
   `::warning title=reaper::no FTP credential set given - nothing was checked` and
   returns 0 (:392-394). The workflow's own header says "A green tick that checked
   nothing would be a lie about the one thing this job asserts", and that is what a
   mistyped or renamed secret produces.
   *Proposed test:* run `main` with all FTP env empty and assert non-zero (or a
   distinct "checked nothing" exit code) so the empty-credential path is red.
3. **A transport error mid-sweep is uncaught.** `list_names` catches only
   `error_perm`; an `error_temp` (`425 Can't open data connection`) or a timeout
   escapes `reap()`. Probe: `UNCAUGHT error_temp: 425 ...`. The step does fail, but
   with a traceback and no `$GITHUB_STEP_SUMMARY`, and `connect` retries once while
   listing does not.
   *Proposed test:* stub `nlst` to raise `error_temp("425")` and assert `main` returns
   1 with a summary line, not a traceback.
4. **`_sync_dumps/` is never swept.** `db-sync-to-mirror.yml:1637` uploads
   `*.b64gz` dumps to `torontoevent.net/_sync_dumps/`, and the reaper's
   `DEFAULT_SUBTREES = ("_sync_tmp",)` does not include it. Not temp PHP, so not an
   execution risk, but it is the same abandoned-scratch-directory shape.
   *Proposed test:* assert `"_sync_dumps"` is in the swept subtrees (and confirm with
   the workflow owner that the dumps are meant to be transient).
5. **`MIN_AGE_MINUTES` vs server clock skew is unverified.** The age comes from the
   *server's* `MDTM`, compared to the *runner's* `time.time()`. Skew eats margin; a
   skewed host makes every file look young (safe, silent) or old (unsafe). The 120-min
   floor has 30 min of margin against the 90-minute sync, so this only matters if skew
   exceeds ~30 min.
   *Proposed test:* feed `_parse_mdtm` a stamp in the future and assert the age clamps
   to 0 (kept), not to a negative age that compares as "young" by accident.

## Merge safety

**#2709 is not safe to merge as-is:** GitHub reports `mergeable: CONFLICTING` against
`origin/main` (`b34b61cc…`). It needs a rebase first; the three silent-green paths
above are worth folding into that rebase.

## Verification of what this branch ships

```
python -m pytest tests/test_remote_docroot_list.py -q
35 passed
```

35 offline tests: parsing, client choice, the auth-vs-empty distinction, the
no-client case, credential hygiene, and the `--diff` mode (appeared/disappeared,
partial-listing refusal, mismatched-docroot refusal, multi-docroot pairs, the
emptied-vs-blind verdict, and a case that proves `--diff` never spawns a client or
reads credentials).

`ruff` is not installed in this environment; the repo's `ruff.toml` selects only
`E9,F63,F7,F821` (syntax/undefined names), which the import-time tests already cover.

## How to use it against the live hosts (gx10, `lftp 4.9.2` + `curl 8.5.0` confirmed)

Read-only; no deletion, nothing written to any host.

```sh
ssh eaguiar2015@192.168.2.52 '
  FTP_HOST=... FTP_USER=... FTP_PASS=... \
  python3 tools/remote_docroot_list.py \
    --remote-dir /findtorontoevents.ca \
    --remote-dir /findtorontoevents.ca/_sync_tmp \
    --remote-dir /tdotevent.ca \
    --json-out /tmp/before.json'
# ... the sweep under review runs ...
# repeat the same command with --json-out /tmp/after.json, then:
ssh eaguiar2015@192.168.2.52 \
  'python3 tools/remote_docroot_list.py --diff /tmp/before.json /tmp/after.json --format text'
```

Credentials are read from the environment prefix, never argv, so nothing lands in
`ps`, shell history or a CI log.
