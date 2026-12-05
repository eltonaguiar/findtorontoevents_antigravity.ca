# Registry revert restored, and the registry is now on the hub page (2026-12-04)

Status: **regression found and repaired, guard added, registry surfaced on
`strategies.html`, local route added. PAPER ONLY — nothing here is money-ready.**

## 1. What was broken: my work had been reverted, silently

Reviewing the board against the record found that seven hand-authored changes
landed on `main` between 17:03 and 17:20 UTC and were **gone by 17:26**, without a
revert commit, a failing check or a conflict:

| Lost | Landed in | Gone by |
|---|---|---|
| `H-306`…`H-315` — ten settled eliminations | `410b842` (17:20) | `37e9ca3` (17:26) |
| `IH-01`…`IH-05` — the rename that resolved the `H-243`…`H-247` collision | `adfb66e` | `37e9ca3` |
| `tests/test_hypothesis_registry_ids.py` — `KNOWN_COLLISIONS = set()` | `adfb66e` | `37e9ca3` |
| `tools/registry_measure.py` — the raised-rules `errors` block | `adfb66e` | `37e9ca3` |
| `updates/2026-12-04-registry-id-collision-resolved.md`, `…-settled-eliminations.md` | `adfb66e`, `410b842` | `37e9ca3` |

`37e9ca3` is `github-actions[bot]`, subject `chore: refresh real forward baby
picks [skip ci]`, and it changed **196 files** with 12,679 insertions and 11,012
deletions — while its own `git add` list is six `battleground/` + `incubator/`
paths. It was not reverting on purpose; it was publishing a stale tree.

Mechanism, in `.github/scripts/safe_push.sh`: when `pull --rebase` and the merge
fallback both fail, the last resort is

```bash
git fetch --depth=1 origin "$TARGET_BRANCH"
git reset --soft FETCH_HEAD      # HEAD := remote tip, INDEX := the runner's OLD tree
git commit -m "$_MSG"            # the whole stale-vs-tip difference becomes ONE commit
```

`reset --soft` keeps the index, so the commit's content is *the runner's checkout*
minus *main's current tip*. Anything another agent landed after the runner
checked out — the registry entries, the tests, the docs — is recorded as
something to undo. The push then succeeds, because a revert is a fast-forward.

The existing `safe_push.sh` guard counts staged **deletions** (`MASS_DELETE_LIMIT`,
added after the 2026-11-26 807-file incident). A revert is not a deletion, so that
guard is blind to this: the file still exists, it just went backwards.

The symptom on `main` was measurable: 217 registry entries, `H-243`…`H-247`
duplicated again (10 entries, 5 ids), and the id-collision guard from `adfb66e`
back to an allowlist of five — the exact state the earlier fix had removed.

## 2. What was changed

**Restored** (byte-for-byte from the commits that produced them, no rewriting):
`reports/hypothesis_registry.json` back to 227 entries with `IH-01`…`IH-05` and
`H-306`…`H-315`; `tests/test_hypothesis_registry_ids.py`; `tools/registry_measure.py`;
both `updates/` documents. Verified superset: the pre-revert file has **zero**
entries or field values that the restored file lacks, so nothing an agent landed
in between is overwritten.

**Guarded**: `tools/check_registry_append_only.py` compares the registry at a
previous commit to the current one and exits 1 naming every id that disappeared.
`.github/workflows/hypothesis-registry-guard.yml` runs it on push against
`github.event.before`, plus `tests/test_registry_append_only.py` (5 tests,
including the exact 2026-12-04 shape). A duplicate id was already loud; a deleted
id is now loud too.

**Surfaced**: `tools/strategy_hub.py` never read `reports/hypothesis_registry.json`
at all — 227 registered hypotheses existed in the append-only record and **none**
of them appeared on `docs/strategy_hub/strategies.html` unless an agent also
submitted a row, so a reader could not tell "nobody tried this" from "tried and
never filed". `registry_coverage_panel()` now renders a
**Hypothesis registry** block: how many are registered, how many carry no row
(newest first, 7-day window, 49 listed on the current data), the per-class
breakdown, `post-hoc` tags from `m107_status`, and — the number that matters —
**171 board rows match no registry entry**, i.e. their evidence was produced
before the rule was written down.

Matching is by declared identity (`id`, `name`, `strategy_name`, `strategy_id`)
and deliberately **not** by `family`: `H-310`'s family `duration_momentum` is a
BOND elimination, and the first version of this panel reported it as "boarded"
because another agent used the same label — the same wrong-link error
`hypothesis_links.json` exists to prevent.

**Routed**: `tools/serve_local.py` now serves `docs/strategy_hub/strategies.html`
at `/strategies.html` and `/audit/strategies.html`. Both returned 404 on
`:5173` while the file was in the tree; the board was only reachable through
`tools/serve_strategy_hub.py` on a second port. Verified 200 after the change.

**Linked**: `README.md` points at the published archive
(`…/archive/` and `…/archive/strategies.html`), which was live but unreferenced.

**Measured**: `tools/backup_drift_report.py` reports commits that exist on local
refs and on no `origin` ref. 2026-12-04: **2,437** such commits across 974 local
branches, dominated by `eaguiar2015@yahoo.ca` (502). Read-only by design — the
guard is that the number is *known*, not that the commits are published.

## 3. Verification

| Check | Result |
|---|---|
| `tests/test_hypothesis_registry_ids.py` on the restored registry | 4 passed (0 duplicate ids, `KNOWN_COLLISIONS` empty) |
| `tests/test_registry_append_only.py` | 5 passed (removal fails, allowlisted removal passes) |
| `tests/test_strategy_hub_registry_coverage.py` | 5 passed (off-board named, post-hoc labelled, no `family` match) |
| Full patched generator on real submissions | `191 strategies from 17 agent(s)`, page written |
| Panel on the restored 227-entry registry | `227 registered rule(s), 220 with no row`; `H-305`, `H-306`, `H-310`, `H-315` all listed |
| `/strategies.html` on a fresh `serve_local` (`:5199`) | 200 (was 404); the long-running `:5173` process serves it after a restart |
| `py_compile` on every touched Python file | OK |

Local `docs/strategy_hub/` was snapshotted and restored, because another agent's
uncommitted render lives there; only `origin/main`'s blob of the generator was
patched, never the local copy (it is ~1,100 lines ahead with other agents' work).

## 4. Still open

- `safe_push.sh`'s last-resort path is the root cause of this class of revert and
  is unchanged. A content-level guard (compare staged paths against the previous
  tip, not just deletion counts) belongs there, but it is shared by ~50 workflows
  and needs its own review rather than a quiet edit here.
- 2,437 commits remain on no origin ref; a private mirror is the durable fix and
  needs an explicit decision on scope.
