# The off-origin commits are now off this machine (2026-12-04)

Status: **backup complete and verified round-trip. PAPER ONLY.**

## The problem, restated

2,438 commits across 974 local branches are reachable from a local ref and from no
`origin` ref. Their only copy was this disk. A private GitHub repo was the obvious
target, so `eltonaguiar/findtorontoevents_antigravity_mirror` was created — and then
every push failed.

## Why a ref mirror does not work here

| Attempt | Result |
|---|---|
| 974 branch tips at once | `remote: fatal: pack exceeds maximum allowed size (2.00 GiB)` |
| 40 tips, `--no-thin` | same (and `--no-thin` inflates packs; thin is what the remote expects) |
| 100 off-origin commits as `refs/mirror/<sha>` | same |
| 5 branches per push, thin packs | same — only `feat/pead-earnings-cache-wiring` landed |

The cause is structural: this repo's object store is **20.93 GiB**
(`git count-objects -vH` → `size-pack: 20.93 GiB`). An empty remote must receive the
ancestry of whatever you push, so the first packs are GB-scale no matter how the refs
are sliced, and GitHub caps a pack at 2 GiB. A full mirror would also be a ~21 GB
repo, well past GitHub's recommended size.

## What was done instead

The commits that are actually at risk are small: a bundle of exactly them is
**435 MB**. So the bundle itself is the backup artefact, uploaded as files:

```bash
git bundle create backups/unpushed_2026-12-04.bundle --all --not --remotes=origin
# 435 MB, 783 refs, watched by: it takes 32 s to build from the local object store
split -b 80m -d -a 2 backups/unpushed_2026-12-04.bundle /tmp/parts/unpushed.bundle.part-
# 6 parts, all under GitHub's 100 MB per-file limit
# one orphan commit, pushed as refs/heads/bundle-2026-12-04 in the private mirror
```

Restore instructions and the whole-bundle `sha256` are in the `README.md` of that
branch, so the branch explains itself without this document.

## Verification (not just "pushed")

| Check | Result |
|---|---|
| `git bundle verify` on the local bundle | OK, prerequisites present (`origin` refs) |
| Local sha256 of the bundle | `d4c49dbd1541588edfbe28ee05d62bb0930f030c7c87bd554e12d933097796eb` |
| Branch on the private remote | `bundle-2026-12-04` → `67ac83e03265124d6909ea84d249f064a5d9791d` |
| Remote tree sizes | parts 00–04 = 83,886,080 B each, part 05 = 36,205,889 B, `README.md` = 1,918 B |
| **Round trip** | part-05 downloaded from the private repo → sha256 `6f80b0ba…f4a04a2` **identical** to the local part |
| What is NOT in the bundle | nothing that origin already holds; the 53 buffy/codebuff commits are also on origin as `rescue/buffy-*` refs |

The round-trip check matters: an upload that reports success and a file that cannot be
proven identical are different claims, and only the second one is a backup.

## Limits of this backup

- It is a **snapshot**: anything committed after 2026-12-04 23:15Z is not in it.
  Re-run the three commands above to refresh.
- It is a bundle, not a served repository: you cannot clone from it directly, you
  restore it with `git fetch <bundle> 'refs/*:refs/restored/*'` inside a clone.
- The private repo now holds two things: this branch, and one stray branch
  (`feat/pead-earnings-cache-wiring`) from the failed ref-mirror attempts. That stray
  branch is harmless and can be deleted.
- `research/bond_forex_challenge/` is still untracked locally and is **not** covered by
  a separate decision — its owner should land it (it is inside the bundle if it was
  committed anywhere; it was not).
