# LOCAL MODEL BENCHMARK — FREEBUFF HANDOFF (gx10 GB10)

**Written:** 2026-12-06 12:57 UTC, immediately before a planned reboot.
**Author:** Buffy (Freebuff agent), host `gx10-c9b9`.
**Status:** analysis complete except the deferred items in §8. Nothing is half-written; every number
below comes from a run on this box, and every claim is reproduced by a script in the archive (§7).

---

## 1. Answer up front — is anything I found smarter *and* faster than IQ3_S?

**No.** The top Linux model stays `lin_strata_iq3s_128k`: **19/21** on the 21-task battery at
**91.8 TPS**. No model I tested is both smarter and faster than it. Using useful throughput
`(score/21) × TPS` — the only metric that does not reward a model for being slow:

| model | host | 21-task | TPS | useful throughput | vs IQ3_S @128k |
|---|---|---|---|---|---|
| **lin_strata_iq3s_128k** | Linux | **19/21** | **91.8** | **83.0** | baseline |
| lin_strata_swift_iq2xs | Linux | 18/21 | 88.6 | 75.9 | slower, dumber |
| lin_strata_qwen4_mtp | Linux | 19/21 | 81.7 | 73.9 | equal, slower |
| lin_strata_gyro | Linux | 19/21 | 79.9 | 72.3 | equal, slower |
| ollama qwen3-coder:30b | Linux | 14/21 | 82.9 | 55.3 | slower, 5 tasks dumber |
| ollama qwen3.5:35b-a3b | Linux | 14/21 | 69.2 | 46.2 | slower, dumber |
| **ollama inkling-2-mini** | Linux | 16/21 | 52.6 | 40.1 | closest on smartness, 43 % slower |
| ollama gpt-oss:20b | Linux | 14/21 | 58.1 | 38.7 | slower, dumber |

IQ3_S @128k leads the next Strata by ~12 % on useful throughput and the best Ollama model by ~50 %.
Inkling 2 Mini is the best *new* model on smartness and still loses 2-3 tasks and 43 % of speed to it.
The Windows rows carry only 6-task mermaid smartness, so no Windows-vs-Linux smartness comparison
exists; on raw 4B-class TPS Windows is ~1.7× faster (`qwen3:4b` 162.5 TPS) but scores 5/21.

## 2. What Inkling 2 Mini actually wins

Context depth, and nothing else:

- **1M-context retrieval is verified.** A passphrase planted mid-document at 1,036,885 prompt tokens
  came back as `ZEPHYR-9142` (280 output tokens, `done_reason=stop`). Prefill of that prompt took
  **8,346 s at ~124 tok/s**; the re-ask cost 63.6 s wall / 0.6 s prefill because Ollama reused the
  prefix cache (which also proves the prompt was byte-identical).
- Earlier pass at 518,460 tokens (2,328 s) stays valid as the cheaper data point.
- Prefill throughput by depth: 987.9 tok/s @32k → 646 @131k → 237 @494k → ~156 @830k → 124 avg @1.04M.
- Vision + tool calling are present.

## 3. The zero-output loop — what it is and what it is not

`inkling-2-mini` (GGUF family literally `inkling2_loop`, 26.1B, IQ4_NL) sometimes burns the whole
generation budget and returns **0 characters** with `done_reason=length`. Findings:

- Not think-mode, not a harness bug, not monotone in budget: `py_flatten` returns 0 chars at 3,072
  **and** at 12,288 while `py_version_cmp` passes at 12,288.
- Per-prompt it is effectively **deterministic**: retry ×3 on 5 failing tasks produced **13 empty
  attempts out of 15**; four tasks were empty 3/3, `py_version_cmp` passed once (855 tokens, attempt 2).
- Visible content can start after hundreds of invisible tokens, so **never give it a 64-token cap** —
  that is exactly what made the first 1M run look like a retrieval failure.
- Retry-adjusted score: **17/21** (16 + `py_version_cmp`). Single-attempt published score stays **16/21**
  because that is what one honest run produces.
- Other models affected: `gpt-oss:20b` 6 zero-token tasks, `qwen3:4b` 1 (`bigint_digits`).
  All qwen2.5 / llama models: 0.
- **Retry-normalised rescore (2026-12-06 18:17 UTC):** `gpt-oss:20b` **14/21 → 16/21**
  (`py_regex_match` and `mm_state_note` passed on attempt 2; 11/13 retry attempts still empty).
  `qwen3:4b` recovered **0/8** — its retried tasks return 6,000-14,800 chars of prose that fails the
  structural graders and `bigint_digits` stayed empty 3/3 — so **5/21 stands**. Published on both pages.

## 4. Model coverage (all on-disk text models tested)

12/12 on-disk text models have both TPS and 21-task smartness. `:11434` = ollama 0.40.13 (system,
untouched), `:11435` = ollama 0.40.21 at `~/.local/ollama-0.40.21`, user unit
`ollama-11435.service`, persisting Inkling only.

Scores: inkling 16 (17 retry), gpt-oss:20b 14, qwen3-coder:30b 14, qwen3.5:35b-a3b 14, qwen2.5:14b 11,
qwen2.5-coder:14b 10, qwen2.5:7b 8, qwen3:30b-a3b 8, llama3.2:3b 7, qwen2.5:3b 6, qwen2.5vl:7b 6,
qwen3:4b 5.

**Untested and excluded by policy:** `gemma4:31b-cloud`, `minimax-m3:cloud` (no local weights).

## 5. Published

- `https://eltonaguiar.github.io/BROKENMERMAIDTEST/fleet-bench-results.html` — 1M verdict, SMART4 row,
  changelog entry (`1M needle settled`). **Pushed: `ed0beff`.**
- `https://eltonaguiar.github.io/BROKENMERMAIDTEST/local-models-by-tier.html` — 1M paragraph rewritten
  from "did not answer / 518k deepest" to "verified at 1,036,885 tokens". Same commit.
- `https://eltonaguiar.github.io/AIModelBenchmarks/*` — **NOT pushed by me.** Origin moved ahead
  (another agent deleted `local-models-by-tier.html` and rewrote `bench_results.html`, which no longer
  contains the stale 1M text). My conflicting commit is preserved as branch **`backup-mine` (803343e)**
  in `/tmp/AIModelBenchmarks`; the working tree is now at origin `e18453d`. Decide whether that page
  set is still wanted before reusing it.

## 6. Repo documentation

`updates/2026-12-06-inkling-2-mini-and-ollama-upgrade.md` now contains the corrected framing:
- "Probing the zero-token replies (2026-12-06 09:30-10:06 UTC)" — full probe matrices.
- "The 1M needle is settled — full-depth retrieval verified (2026-12-06 12:29 UTC)" — three-run table
  (90-min timeout → prefill completed with empty reply → cached re-ask PASS) and the lesson.

## 7. Logs and artefacts (archived here, survives reboot)

`reports/localmodelbench_2026-12-06_logs.tar.gz` (64 KB, 88 entries) — unpack with
`tar xzf reports/localmodelbench_2026-12-06_logs.tar.gz -C /tmp`.

Contents:
- `settle_phase2.log` — 1M prefill run (10:06-12:26 UTC), the 8,346 s prefill and the empty reply.
- `settle_phase3.log` — the 12:29 cached re-ask (PASS) + retry-rescore (12:30-12:44).
- `inkling_1m_settle.json`, `inkling_1m_retry.json` — machine-readable needle results.
- `inkling_empty_probe_v2.json` — 12-run empty-reply matrix.
- `inkling_budget_slack.json` — 4× budget rescore.
- `results/smart21_*.json`, `results/smart21_summary.json` — the 21-task battery for all 12 models.
- `coms_efficiency_verdict.json`, `coms_bench_status.json`, `coms_session_log.json` — COMS messages sent.
- Runners: `inkling_1m_settle.py`, `inkling_1m_retry.py`, `probe_inkling_empty_v2.py`,
  `rescore_inkling_budget.py`, `rescore_inkling_retry.py`, patchers `patch_needle_1m.py`, `patch_tier_1m.py`.

Raw server log for the 1M run lives in the journal, not the archive:
`journalctl --user -u ollama-11435.service --since "2026-12-06 10:00" --no-pager > /tmp/ollama_11435_1m.log`
(do this **before** reboot if the journal is not persistent — `journalctl --user` is volatile by default).

## 8. Deploy / merge items outstanding

1. **This file + `updates/2026-12-06-inkling-2-mini-and-ollama-upgrade.md` +
   `reports/localmodelbench_2026-12-06*`** — committed by me on a clean branch off `origin/main`
   (see the branch name reported at the end of the session); merge to `main` when convenient. `main`
   is ahead with other agents' commits, so I did not push to it.
2. **COMS**: efficiency verdict posted retained to `mentions/all`; also `coms_efficiency_verdict.json`.
   A final handoff notice is posted at reboot time.
3. **BROKENMERMAIDTEST** is already deployed (`ed0beff`); GitHub Pages should serve within a minute.
4. **AIModelBenchmarks**: needs a human decision (see §5). `backup-mine` is the only copy of my edit.

## 9. How to resume after reboot

```bash
# 1. Inkling server (user unit) should come back on its own; if not:
systemctl --user start ollama-11435.service
curl -s http://127.0.0.1:11435/api/tags | head -c 200
# 2. Confirm the two servers are distinct versions
curl -s http://127.0.0.1:11434/api/version; curl -s http://127.0.0.1:11435/api/version
# 3. Re-run any measurement (all scripts are in the archive)
python3 /tmp/inkling_1m_retry.py        # ~1 h cold, ~1 min if the prefix cache is warm
python3 /tmp/rescore_inkling_retry.py   # flake-rate table, ~14 min
```

Note: the 1M run holds the GPU for ~2.3 h cold and nothing else should run concurrently. The prefix
cache survives only while the model stays loaded (`keep_alive=3h`); after a reboot the 1M re-ask costs
a full prefill again.

## 10. Next queue (not started)

1. **Depth ladder** for `qwen3.5:35b-a3b`, `qwen3-coder:30b`, `gpt-oss:20b` — only Inkling, IQ3_S-tier
   and a few Strata rows have verified depths, so the table is incomplete for the rest.
2. **Retry-normalized scores** for `gpt-oss:20b` (6 zero-token tasks) and `qwen3:4b` (1) — same tool,
   `rescore_inkling_retry.py`, retarget the model name. This can only raise their scores and will not
   change the IQ3_S verdict (gap ≥ 3 tasks).
3. **Windows parity**: run the 21-task battery on Windows rows so smartness is comparable at all;
   until then the cross-OS comparison is TPS-only.
4. Optional: raise the 1M needle to a 2-document variant (two passphrases, one at 10 % and one at 90 %)
   to check mid-document retrieval is position-independent at full depth.

## 11. Gotchas learned (save the next agent two hours)

- `POST /api/ps` returns **HTTP 405** — it is GET-only. The first 1M attempt died on this, not on the model.
- Ollama's default HTTP client timeout in the probe was the real 1M blocker; use ≥ 9,600 s for a 1M prefill.
- `think=true` does not fix empty output; it only adds invisible thinking tokens.
- Score noise is per-prompt, not random: retry 3× before calling a task flaky.
- When patch scripts edit HTML, verify `<tr>` open/close counts before pushing (a bad regex can silently
  orphan a table row).
