# consult_multi: health measured instead of asserted (2026-12-08)

Follow-up to `updates/2026-12-07-consult-multi-repair-and-t4-coverage.md`. That repair fixed the
key parser and the retired default models; this pass found that the **status column it added was
a dated snapshot**, so it went stale within a day and reported a dead provider as live.

## What was broken

Re-running `--fanout diverse5` on 2026-12-08 returned 3 usable answers of 5, while
`--list` still printed `groq … live (completion verified)` — the string was a hand-written
constant from the 12-07 sweep, never re-measured. A reader had no way to tell the two apart.

Each failure was then attributed by measurement rather than by inference:

| Finding | Measurement | Verdict |
|---|---|---|
| groq `HTTP 401 Unauthorized` | both notebook entries probed directly against `/openai/v1/models` → 401 each (values differ, both `gsk_…`, 56 chars) | **key revoked upstream.** Not a parser defect, not a model-name defect |
| gemini `HTTP 503` inside a fan-out | `gemini-flash-latest` → 503; `gemini-2.5-flash` → `ok`; 5/5 isolated calls at 1 s spacing → `ok` | model **alias** points at a saturated model, and the free tier answers 503 (not 429) when its per-minute window is spent |
| `reasoning4` returned 2/4 | `nvidia/nemotron-3.5-ultra-550b-a55b` → 404 on NIM; `gemini-pro-latest` → 429 on the free key | two dead peers baked into the preset |

## What changed

- **`--probe [names]`** — a live one-line completion per provider, printed with the timestamp,
  exit 0 only when every probed provider answered. This is now the only source for provider
  health; `_PROVIDER_STATUS` is labelled as a dated snapshot and `--list` says so in its header.
- `gemini_api` default `gemini-flash-latest` → **`gemini-2.5-flash`** (the alias was the 503).
- `diverse5` / `fast4` gemini peer follows the new default; `reasoning4`'s two dead peers are
  replaced with models that answered (`nemotron-3.5-bolt-e4b`, `gemini-2.5-flash`).
- **One retry on 429/503** in the Gemini call path, after a 3 s pause. Without it the same model
  lost its peer at random inside a fan-out while passing every isolated probe.
- The fan-out now closes with `N/M peers answered — failed: …`. The preset's peer count is what
  was *asked for*; a 3-of-5 run must not read as a 5-way consensus.

## Verified (2026-12-08)

- `python3 -m py_compile tools/consult_multi.py` → OK.
- `--probe nvidia,nous,together` → `3/3 answered`, exit 0.
- `--probe groq,gemini_api` → both ERROR, `0/2 answered`, exit 1 (the error path is real).
- `--fanout reasoning4` → **4/4** answered (was 2/4).
- `--fanout diverse5` ×2 → **4/5** both runs, `failed: groq` only.
- `--fanout fast4` → 3/4, `failed: groq` only.

## Preset second pass — the groq slot (2026-12-08)

With groq's key gone, `diverse5` capped at 4/5 and `fast4` at 3/4. Every other provider was
probed before touching the presets, and none answers today: mistral 429, cloudflare 401,
huggingface 401, cerebras 402, deepinfra 402, hypereal 402, aimlapi 403, github_models returns a
non-JSON body, fireworks has no key at all. **Four live accounts** — nvidia, together, nous,
gemini_api — is the whole usable fleet, so a 5-peer preset must reuse one account.

- `diverse5`: groq/`gpt-oss-20b` → **gemini_api/`gemini-2.5-flash-lite`** (smaller sibling of the
  `gemini-2.5-flash` peer).
- `fast4`: groq/`gpt-oss-20b` → **nous/`openai/gpt-oss-120b`**, which keeps four distinct
  accounts.
- Rejected candidates, all probed rather than assumed: `nvidia`'s `openai/gpt-oss-120b` and
  `meta/llama-3.3-70b-instruct` → **410 Gone** on our tier; `together`'s
  `meta-llama/Llama-3.3-70B-Instruct-Turbo` and `Qwen/Qwen3-235B-A22B-Instruct-2507` → **400**.

**Honest caveat, stated in the code comment:** these presets now measure *model* diversity, not
vendor independence. An account-level outage or balance block takes out two peers at once. A
real 5th account needs a new groq or mistral key.

**Verified:** `--fanout diverse5` → **5/5**; `--fanout fast4` → **4/4**.

## State

- groq stays broken until a new key is pasted into `~/dbpasses.txt`: **money/credential, not
  code.** `--list` now says exactly that instead of "live".
- Remaining blocked providers are unchanged and still account-level: cerebras 402, huggingface
  402, deepinfra 402, aimlapi 403 `ALL_TIME_LIMIT_EXCEEDED`, hypereal 402 (199 of 200 credits),
  fireworks no key at all.
- No push. No CI impact (both files are outside any workflow's path globs).
