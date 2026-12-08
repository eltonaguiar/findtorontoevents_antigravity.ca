# Served hub blanked BD-02/04/08/10 — root cause and repair (2026-12-08)

**One paragraph.** The board on `192.168.2.52:8099` showed four bond strategies
(`BD-02`, `BD-04`, `BD-08`, `BD-10`) as `BLOCKED_ON_DATA` with `n=0`. They were
not blocked — the previous committed hub still carried 105 / 85 / 143 / 122
trades for them. A scheduled GitHub Actions job rebuilt the hub on a machine with
no price cache, one empty cell in the freshly downloaded TLT panel made the four
bond rules crash, the rules' submission file lost those rows, and the hub's
"keep the copy with more trades" rule therefore kept the empty copies. Every
check the CI gate made still passed, so the blanked hub was committed and the
` :8099` server — which just mirrors `origin/main` — published it.

## The three states

| state | commit | hub `generated_at` | BD-02 | BD-04 | BD-08 | BD-10 |
|---|---|---|---|---|---|---|
| last good committed hub | `66d7c0a3` | 2026-12-08T00:01:02Z | ELIMINATED 105 | RETIRED 85 | RETIRED 143 | ELIMINATED 122 |
| blanked committed hub (= served before this fix) | `55c23c2d` | 2026-12-08T01:22:32Z | BLOCKED_ON_DATA 0 | BLOCKED_ON_DATA 0 | BLOCKED_ON_DATA 0 | BLOCKED_ON_DATA 0 |
| served now | `66d7c0a3` payload, `1f6a1486` tree | 2026-12-08T00:01:02Z | ELIMINATED 105 | RETIRED 85 | RETIRED 143 | ELIMINATED 122 |

Both ports (`:8099` and `:8098`) serve the same worktree, so both were blanked
and both now carry the evidence.

## Why it blanked (the chain)

1. `.github/workflows/strategy-exploration.yml` (cron `12 */6 * * *`) runs
   `tools/cron_explore_strategies.py` on `ubuntu-latest`, which first refreshes
   `data/cache/hub_scan/*.csv` from yfinance `period='max'`. The **in-progress last
   bar** downloads with a `NaN` close, which pandas writes into `TLT_1d.csv` as an
   empty field.
2. `tools/unblock_rules.py`'s `tlt_bars()` did `float(r["open"])` / `float(r["close"])`
   with no guard, so every bond rule raised:
   ```
   BD-02  ERROR ValueError: could not convert string to float: ''
   BD-04  ERROR ValueError: could not convert string to float: ''
   BD-08  ERROR ValueError: could not convert string to float: ''
   BD-10  ERROR ValueError: could not convert string to float: ''
   ```
   (verbatim from `updates/strategy_exploration_2026-12-08.md` in commit `55c23c2d`)
3. The four rules emitted no trades, so `docs/strategy_hub/submissions/buffy_unblocked.json`
   was rewritten from **7 rows / 243,193 B to 3 rows / 44,621 B**, and
   `research/theory_lab/unblocked_ledger.json` shrank by 6,428 lines.
4. The hub generator de-dupes an id by keeping the copy with more trades. With the
   unblocked copy gone, `BD-02/04/08/10` fell back to their `buffy.json` copies:
   `status=BLOCKED_ON_DATA`, `evidence` reduced to `{n: 0, window: ...}`,
   `source_file: buffy.json`.
5. `tools/ci_anchor_gate.py` asserted only four benchmark anchor stamps,
   `ann_method`, `forward_window`, OOS rows and the benchmark method. None of those
   moved when the evidence disappeared, so the gate passed, the workflow committed
   as `55c23c2d`, and the 10-minute mirror checkout published it.

The peer claim ("main blanked these ledgers") was right about the *effect* and
wrong about the *record*: until 01:23:41Z `origin/main` held the evidence. It also
quoted a `00:26:58Z` stamp that no commit carries — enumerating every commit that
touched the hub since 22:00Z yields only `23:06:41Z`, `00:01:02Z` (good) and
`01:22:32Z` (blanked). `00:26:58Z` was an uncommitted local regen.

## What changed

1. **The served payload is restored and pinned — `~/hub-serve-pin.py`, called by
   `~/hub-serve-main-refresh.sh`.** Each 10-minute tick now fetches `origin/main`,
   force-checks out the tree, then checks the hub's four BD rows. If `origin/main`'s
   hub passes, it is served and `pinned=false`. If it fails, the newest `origin/main`
   commit whose hub passes is checked out over the four generated artifacts
   (`strategies_hub.json`, `strategies.html`, `strategies.json`, `drilldown_v4.html`)
   and the reason is written to `.kb/hub-serve-pin.json` (also served as
   `/HUB_PAYLOAD_PIN.json`). It is self-healing: the moment a passing hub reaches
   `main`, the next tick serves it and clears the pin.
   *Why not regenerate on the host:* a host regen is not a faithful reproduction of
   `origin/main` (no gitignored `pbo_cscv.json` → CANDIDATEs get capped to OBSERVE,
   different cache horizon), so it would publish a third, uncommitted variant
   instead of the committed record.
2. **A gate that makes silent blanking impossible — `tools/ci_anchor_gate.py
   --check-evidence-regression`.** It reads the pre-regen hub from git (`HEAD` by
   default) and fails when a candidate hub takes any row that carried
   `evidence.n >= 25` down to `n = 0`, or drops the row entirely, or when the
   baseline cannot be read (fail-closed). It names the id, both `n` values, both
   statuses and the source-file flip.
3. **Wired into `.github/workflows/strategy-exploration.yml`**, before and after the
   canonical-hub restore in the gate step. On failure the workflow restores the
   committed hub **and** now leaves `buffy_unblocked.json` /
   `unblocked_ledger.json` out of that commit, so a broken regen cannot quietly
   rewrite the board's source of record either.
4. **`tests/test_ci_anchor_gate_evidence_regression.py`** — 7 tests: the real
   blanking fails, an identical hub passes, a legitimate shrink (105 → 92) is not a
   blanking, a dropped row fails, a sub-threshold baseline is not examined, gated ids
   missing from both sides fail, and the workflow actually passes the flag.

## Verification

```
$ curl -s http://192.168.2.52:8099/strategies_hub.json | jq '{generated_at, rows:(.strategies|length)}'
{"generated_at":"2026-12-08T00:01:02.285207+00:00","rows":296}
BD-02 ELIMINATED n=105   BD-04 RETIRED n=85   BD-08 RETIRED n=143   BD-10 ELIMINATED n=122

$ systemctl --user start hub-serve-main-refresh.service        # timer path, run twice
hub payload: PINNED to 66d7c0a3dc34 (generated_at 2026-12-08T00:01:02Z) because origin/main 1f6a1486cadf is blanked: BD-02 n=0, BD-04 n=0, BD-08 n=0, BD-10 n=0
hub payload: re-applied pin to 66d7c0a3dc34 (origin/main hub still fails the evidence check)

$ python tools/ci_anchor_gate.py docs/strategy_hub/strategies_hub.json \
      --check-evidence-regression --baseline-git 66d7c0a3dc34b
evidence regression check: 207 baseline row(s) with n>=25 examined
  LEDGER EVIDENCE LOST on 4 row(s) - this regen blanked committed evidence:
    BD-02: evidence n 105 -> 0 (status ELIMINATED -> BLOCKED_ON_DATA, source buffy_unblocked.json -> buffy.json)
    ...
rc=1

$ python tools/ci_anchor_gate.py <good hub> --check-evidence-regression --baseline-git 66d7c0a3dc34b
evidence regression check: OK (no committed ledger evidence was blanked)      rc=0

tests: 7/7 pass
```

## Still open

- **`#1569`** — "fix(unblock): resolve the TLT panel via panel_paths, keep a row per
  rule (455 bond trades restored)" — is **open, not merged**. That PR's
  `panel_bars()` skips rows whose close is non-numeric, which is exactly the line
  that raised here. Until it merges, `main`'s exploration run will keep producing the
  blanking; the new gate stops it from being published, and the served page stays on
  the last good payload.
- Nothing was pushed to `main`. The gate + test + this artifact live on
  `fix/hub-evidence-regression-gate` — **PR #1576**, head `55d9daecebb5`, all 15 checks SUCCESS
  including `test (3.11)` / `test (3.12)` (the full ~9.4k-test suite).
- The served guard needs no follow-up: an unattended 10-minute tick at `03:32:46Z`
  (origin/main had moved to `5a7636ee`) re-applied the pin and the payload stayed at
  `generated_at 2026-12-08T00:01:02Z`, 296 rows, BD `n=105/85/143/122`.

Machine-readable companion: `docs/review_2026-12-08/hub_regen_drift_verification.json`.
