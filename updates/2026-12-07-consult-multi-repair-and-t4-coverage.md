# consult_multi provider repair + T4 coverage fix + zero-close ADR (2026-12-07)

Three threads, all previously reported as "impossible" and all traced to a defect on our
side rather than to the vendors or the ledger.

## 1. `tools/consult_multi.py` — keys parsed as missing, defaults pointing at retired models

**What was broken.** `--fanout diverse5` returned 1 usable opinion out of 5. Every cloud
consult provider in the fleet had been written off as dead. Four independent defects:

| Defect | Evidence | Effect |
|---|---|---|
| Key labels matched by **exact string** | `~/dbpasses.txt` now says `TOGETHER API KEY- DEC52026 (keyid_...)` and `GITHUB MODELS API KEY_DEC52026 - December 5 2026:` | together, deepinfra, cloudflare and github_models all resolved to *nothing* — four live keys reported as absent |
| Value line taken **verbatim** | Gemini's value line is `AQ.Ab8...--xy        # in kilo.jsonc (works native+openai-compat, quota <10>)` | 70 chars of prose inside the "key"; URL came out with spaces and urllib refused it ("URL can't contain control characters"), logged as a malformed key |
| **Retired default models** | `qwen/qwen3-32b` (groq), `llama3.1-8b` (cerebras), `moonshotai/kimi-k2.6` (nvidia), `Hermes-4-405B` (nous) are all absent from the live `/v1/models` | 404/410 on every call, read as "provider dead" |
| Response parser assumed `content` is a string | gpt-oss-20b and qwen4-35b return `content: null` with the text in `reasoning_content` | a 0-byte answer file (groq) and `TypeError: data must be str, not NoneType` (nous) |

**What changed.**

- `_KEY_LABELS` → `_KEY_PATTERNS`: anchored regexes per env var, most-preferred first, so a
  renamed notebook entry still resolves. Cloudflare's live credential is the gateway token
  (`CLOUDFLARE GATEWAY API EDIT TOKEN`) because the old `Cloudflare API key:` line now reads
  "ROTATED ON DEC 5 2026" with no key under it.
- `_sanitize_key()`: cut at `#`, keep the first token, strip wrapping quotes/commas.
- `_content_of()`: falls back to `reasoning_content` / `reasoning` / `choice.text`, and raises
  an explicit "raise --max-tokens" error instead of returning an empty string.
- Gemini's parser raises with `finishReason` / `blockReason` instead of `KeyError`.
- GitHub Models endpoint moved from the dead `models.inference.ai.azure.com` (DNS failure) to
  `models.github.ai`.
- Default models replaced with ones that **answered a real completion**, not merely ones that
  appear in the listing: nvidia lists `google/gemma-3-12b-it` and returns 404 for it, so the
  listing is not an entitlement check.
- Presets carry only verified providers. `diverse5` used to be 1-of-5 live.
- `--list` now prints a per-provider status line separating "key defect" from "account block",
  so this is not re-diagnosed from scratch next time.

**Verified.** `--list` shows the live/blocked split. `--fanout diverse5` → **5/5** real answers
(90–247 chars each), was 1/5. Remaining providers fail at the **account** level, not on a key:
cerebras 402 (free quota gone), huggingface 402 (pre-paid credits), deepinfra 402 (balance),
aimlapi 403 (`ALL_TIME_LIMIT_EXCEEDED`), hypereal 402 (199 of a 200-credit minimum), fireworks
has no key in the file at all, mistral is a transient 429. Those are money, not code.

## 2. `antigravity_review_Nov192026` — T4 coverage defect fixed

Branch `fix/t4-price-reconciliation-coverage` (worktree `/tmp/agr-t4`, **unpushed**, no PR).

**Root cause.** `check_T4` requires `matched >= 400`. The reconciler sampled 600 trades and
matched 352 (58.7%): 600 × 0.587 = 352. The **sample size**, not the ledger, made the floor
unreachable, and three exclusion rules removed rows the gate's own convention could have priced.

**Fixed.** `--sample 0` measures every valid trade; `path_for_any()` falls back adjusted → raw
(a raw-panel-only symbol was reported `no_price_file`); `tradeable_next_open` no longer requires
a bar on the stamped day (it reads the first bar *after* the stamp, so weekend/holiday stamps
were excluded for a condition the gate never checks); the same-bar misses move to
`convention_unmeasurable` so `excluded` no longer contradicts `matched`; and
`no_bar_after_entry_or_exit` is split into `entry_after_last_cached_bar` /
`exit_after_last_cached_bar` / `no_bar_between_entry_and_exit` with `cache_edge.last_cached_bar`
published — a stamp past the last bar is a **stale panel**, and the report now says so.

**Verified** on a synthetic fixture (980 trades; one symbol adj-only, one raw-only; 327
Saturday-stamped): `matched=980 of 980`, `within=100.0`, `check_T4 -> True (within=100.0
matched=980 ...)`, and `--sample 600` still yields `matched=600`. The real
`docs/ledger_reconciliation.json` is **not** regenerated: this clone has no price cache
(`diag/edge/data` is local and uncommitted), so the published 352/600 figures stand as the last
real measurement. Run `python tools/ledger_reconcile.py --json docs/ledger_reconciliation.json`
on a machine with the panel.

Note this does **not** green T4: `within_pct` is still 17.6% against an 80% hurdle. Coverage is
now measurable, which is exactly what was missing before any re-pricing decision.

## 3. ADR — zero closed forward trades in a fail-closed gate

`docs/adr/0001-zero-closed-forward-trades.md` in the same branch. Proposal: keep
`PASS ⇔ fresh and closed > 0`, add **PENDING** as a third *reported* state that still blocks
(`--strict` exit 3), requires `fresh` plus at least one runnable registry row, carries a
`deadline_days` after which it escalates to FAIL, and never substitutes registry progress for a
close. Rejected: treating zero closes as a skip, `closed >= 0`, and counting paper/backtest rows
as closes. The gate stays red; an operator just learns which of three things is true.

## Checks run

- `python3 -m py_compile tools/consult_multi.py` → OK; `--list` renders.
- `--fanout diverse5` → 5 files, 90–247 chars, no ERROR entries (was 1 valid + 3 errors).
- `python3 -m py_compile tools/ledger_reconcile.py` → OK in the worktree.
- Fixture: `ledger_reconcile.py` (default and `--sample 600`) + `check_T4()` → `True`,
  `matched=980`.
- Not run: the real reconciliation (no price cache here); no CI on the antigravity branch
  (unpushed).

## State (published 2026-12-07)

- **findtorontoevents_antigravity.ca PR #1561** — <https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/pull/1561>
  (`fix/consult-multi-provider-keys`): `tools/consult_multi.py`, this doc, the COMS record.
  The commit was cherry-picked onto `origin/main` (`f0933ae5`) in a clean worktree, because
  its original parent sat 30 other agents' commits ahead of main — only these three files
  are in the PR.
- **antigravity_review_Nov192026 PR #23** — <https://github.com/eltonaguiar/antigravity_review_Nov192026/pull/23>
  (`fix/t4-price-reconciliation-coverage`): `tools/ledger_reconcile.py`,
  `docs/fill_convention.md`, `docs/adr/0001-zero-closed-forward-trades.md`. One commit on
  `origin/main` (`48ea4b3`), no foreign history.
- `fix/protected-path-guard-stale-branch` (6 files) is still committed locally and unpushed —
  it was out of scope for this turn and is unchanged.

Neither PR claims a gate now passes: T4 still measures `within=17.6%` against an 80% hurdle
and T1 still has `closed_tests=0`. Both fixes remove measurement defects, not evidence
requirements.
