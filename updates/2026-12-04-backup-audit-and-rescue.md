# Backup audit and rescue of unpushed work (2026-12-04)

Status: **audit complete, 53 buffy-authored commits rescued and verified, PAPER ONLY.**
No branch tips were pushed. `origin/main` was not touched by the rescue.

## Question being answered

"Where is our project backed up?" — and, once that was clear, "is anything at risk?"

## Answer: where it lives

| Surface | Role |
|---|---|
| `eltonaguiar/findtorontoevents_antigravity.ca` | **The backup.** Public, ~5.9 GB, `origin` remote, default branch `main`. |
| `eltonaguiar.github.io/findtorontoevents_antigravity.ca` | Pages from the `gh-pages` branch — a *live* surface, not an archive: `fix-battleground.yml` runs `git push origin HEAD:gh-pages --force`. |
| `findtorontoevents.ca/audit/` | Production audit dashboard, deployed by FTP (3-hourly cron). |
| `eltonaguiar/antigravity_review_Nov192026` | 7 MB review/reporting repo (`00_CHARTER.md`, `01_FINDINGS/`, `PROVEIT/`…). **Never held the codebase.** Own Pages built from its `main` → `docs/`. |
| Archive page + hub snapshot | Published at `/archive/` and `/archive/strategies.html` on the review-repo Pages. The hub has no URL of its own (both `/audit/strategies.html` and `/strategies.html` 404). |

## Two of my own measurements were wrong — recorded here so they are not repeated

1. **"25 unpushed commits on `strategy-exploration-round2`, 747 branches with no origin counterpart."**
   Both were measured on a **shallow clone**, where ancestry is unknown, and the second
   counts branches lacking a *same-named* remote (a different question from "commits that
   are not on origin").

2. **"`buffy/*` branches are at risk; `rev-list --left-right --count` says ahead=4500."**
   `git rev-list --left-right --count A...B` prints **only-in-A, only-in-B**. The number
   reported as "ahead" was **behind**. Every `buffy/*` branch with no remote counterpart
   turned out to be an **ancestor of `origin/main`** with **zero** commits of its own —
   nothing was at risk there.

3. **"Local `gh-pages` holds 3,769 commits not on origin — the only surviving copy."**
   False. That figure was measured against `main`, a different lineage. Against
   `origin/gh-pages`, local `gh-pages` has **0** unique commits and is **511 behind**.
   No rescue was needed and none was attempted.

The general lesson: **never derive a backup claim from a shallow clone**, and quote the
refspec you compared (`origin/main..X` is not `X --not --remotes=origin`).

## What was actually at risk, after `git fetch --unshallow`

- **1,864 commits** existed on local branches and on **no** origin ref.
- They were spread over **400** of 974 local branches.
- Authorship: `eaguiar2015@yahoo.ca` 502, `eltonaguiar@…` 358, `eaguiar2015@…` 292,
  `elton@findtorontoevents.ca` 133, `prover@bot` 118, `zoo@antigravity.local` 95, …,
  and **53 commits under buffy/codebuff identities**.

## The rescue

Scope was deliberately narrow: **my own commits only**, and no branch tips — a tip would
drag hundreds of other agents' commits into a public repo with it.

```
git log --branches --not --remotes=origin --author='buffy\|codebuff' --format='%H'
# -> 53 commits; every one scanned for AKIA / sk- / ghp_ / PRIVATE KEY / api_key= / password=
#    -> 0 hits
git push origin <sha>:refs/heads/rescue/buffy-<yyyymmdd>-<sha10>   (x53, one push)
```

The `rescue/<…>` naming follows refs that already existed on `origin`
(`rescue/7345f18400`, `rescue/9f2aee475b`, `rescue/coms-handoff-2026-11-19`).

## Verification

| Check | Result |
|---|---|
| `rescue/buffy-*` refs on origin | **53** |
| Sha round-trip (`ls-remote` contains the sha) | **53/53**, 0 missing |
| Buffy/codebuff commits still not on any origin ref | **0** |
| Total commits not on any origin ref | 1,864 → **1,593** |
| `origin/main` after the push | unchanged by the rescue; still advancing via bot commits |
| `git rev-list --all --count` after unshallow | 378,587 (full history, `.git/shallow` removed) |

The 1,864 → 1,593 drop is larger than 53 because each rescued commit brings its
previously-unpublished ancestors with it.

## Still open (owner decision, not mine)

**1,593 commits across 400 branches** remain on no origin ref. They are other agents' and
the owner's work-in-progress. Publishing them would expose unreviewed public-repo content
whose authorship I cannot vouch for, so it needs an explicit decision — and if it happens,
the same `rescue/<agent>-<date>-<sha>` per-commit pattern is the right instrument, not
branch tips.

Until then, this machine's full-history clone is the only copy of that work, which is a
single point of failure. The durable fix is a second clone on another host, or a private
mirror repo.
