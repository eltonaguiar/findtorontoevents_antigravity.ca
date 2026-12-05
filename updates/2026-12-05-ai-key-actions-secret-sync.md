# 2026-12-05 — AI key rotation propagated to GitHub Actions secrets

Follow-up to `updates/2026-12-05-key-liveness-inventory.md`. The user rotated a
batch of AI credentials and marked each rotated entry in `~/dbpasses.txt` with a
`DEC52026` / "rotated Dec 5 2026" header on the line **above** the key. This
records what was re-probed, what was pushed into the repos' Actions secrets, and
what could not be propagated because the rotated value is itself dead.

No secret value appears below; masks are first 6 + last 4.

## 1. Liveness of every DEC52026-marked key

| Key (header line) | Mask | Source line | Probe | Verdict |
|---|---|---|---|---|
| SILICONFLOW.com API KEY | `sk-icc…gviv` | 61, 812 (dup) | `api.siliconflow.com/v1/models` | **ALIVE** 200 |
| SUBQ Token | `sk-pro…HjBK` | 137 | `api.openai.com/v1/models` | DEAD 401 |
| SUBQ_API_KEY_FREE | `sk-pro…k1ZC` | 140 | `api.openai.com/v1/models` | DEAD 401 |
| GIT_PAT_CLASSIC | `ghp_Zz…p8dC` | 143 | `api.github.com/user` | **ALIVE** 200 |
| Cloudflare API key | `cfut_q…63e4` | 148 | `/client/v4/user/tokens/verify` | **ALIVE** 200 |
| GEMINI_DEC52026 (new `AQ.` format) | `AQ.Ab8…fCrQ` | 184 | `generativelanguage…/v1beta/models` | **ALIVE** 200 |
| GITHUB MODELS API KEY | `github…tB4h` | 189 | `api.github.com/user` | **ALIVE** 200 |
| OPENROUTER free (Dec 5) | `sk-or-…28df` | 316 | `openrouter.ai/api/v1/key` | **ALIVE** 200 |
| GROK NEW | `xai-zW…IUQg` | 360 | `api.x.ai/v1/models` | DEAD 403 `API key is currently blocked` |
| GROK NEW2 | `xai-ST…xfts` | 362 | `api.x.ai/v1/models` | DEAD 403 `API key is currently blocked` |
| KILOCODE_API_KEY | `eyJhbG…d1Fc` | 368 | `api.kilocode.ai/api/openrouter/v1/models` | **ALIVE** 200 |
| OPENAI_KEY (rotated) | `sk-pro…_AoA` | 379 | `api.openai.com/v1/models` | **ALIVE** 200 |
| VERCEL AI API KEY | `vcp_1K…XpTg` | 429 | `ai-gateway.vercel.sh/v1/models` | DEAD 401 |
| MISTRAL (Nov 27, not DEC) | `mstrl_…4ELo` | 806 | `api.mistral.ai/v1/models` | **ALIVE** 200 (included: the repo secret predates it) |
| HYPERBOLIC "NEW verified" (Dec 4) | `sk_liv…RKjY` | 817 | `api.hyperbolic.xyz/v1/models` | DEAD 401 — the older `sk_liv…--EA` (line 157) is the live one |

## 2. Secrets updated

Pushed with `gh secret set <NAME> --repo <repo>` reading the value from stdin
(never as an argv, so it cannot appear in `ps` or shell history). Verified by
`.updated_at` in the Actions secrets API — `created_at` does **not** change when
an existing secret is overwritten, so `updated_at` is the correct proof for an
in-place update (it was `created_at` that proved the earlier delete/restore).

| Repo | Secret | New value source | Value mask | `updated_at` |
|---|---|---|---|---|
| findtorontoevents_antigravity.ca | OPENAI_API_KEY | line 379 | `sk-pro…_AoA` | 2026-12-05T10:30:34Z |
| findtorontoevents_antigravity.ca | OPENROUTER_API_KEY | line 316 | `sk-or-…28df` | 10:30:35Z |
| findtorontoevents_antigravity.ca | GEMINI_FREE_KEY | line 184 | `AQ.Ab8…fCrQ` | 10:30:36Z |
| findtorontoevents_antigravity.ca | GOOGLE_AI_API_KEY | line 184 | `AQ.Ab8…fCrQ` | 10:30:37Z |
| findtorontoevents_antigravity.ca | GEMINI_API_KEY (**new**) | line 184 | `AQ.Ab8…fCrQ` | created 10:30:37Z |
| findtorontoevents_antigravity.ca | MISTRAL_API_KEY | line 806 | `mstrl_…4ELo` | 10:30:38Z |
| findtorontoevents_antigravity.ca | HYPERBOLIC_API_KEY | line 157 | `sk_liv…--EA` | 10:30:39Z |
| findtorontoevents_antigravity.ca | KILO_API_KEY | line 368 | `eyJhbG…d1Fc` | 10:30:40Z |
| findtorontoevents_antigravity.ca | OFOX_AI_KEY | line 304 | `sk-of-…DkNa` | 10:30:40Z |
| …-archive-2026-05-23 | OPENAI_API_KEY | line 379 | `sk-pro…_AoA` | 10:30:41Z |
| …-archive-2026-05-23 | KILO_API_KEY | line 368 | `eyJhbG…d1Fc` | 10:30:42Z |
| TORONTOEVENTS_ANTIGRAVITY | OPENAI_API_KEY | line 379 | `sk-pro…_AoA` | 10:30:43Z |
| TORONTOEVENTS_ANTIGRAVITY | GEMINI_FREE_KEY | line 184 | `AQ.Ab8…fCrQ` | 10:30:44Z |
| TORONTOEVENTS_ANTIGRAVITY | MISTRAL_API_KEY | line 806 | `mstrl_…4ELo` | 10:30:44Z |
| TORONTOEVENTS_ANTIGRAVITY | HYPERBOLIC_API_KEY | line 157 | `sk_liv…--EA` | 10:30:46Z |

`GEMINI_API_KEY` did not exist before this run even though
`pick-funnel-nightly.yml:28` reads it — that workflow was silently getting an
empty string. It now exists.

`GH_PAT` and `GH_MODELS_API_KEY` were already refreshed with the two DEC52026
GitHub tokens at 10:19Z during the earlier restore, so they were not touched
again.

## 3. Rotations that could NOT be propagated

| Rotated key | Why | Effect on the repos |
|---|---|---|
| SUBQ Token, SUBQ_API_KEY_FREE | 401 — rotated value is invalid | No secret consumes them; nothing to do. |
| GROK NEW, GROK NEW2 | 403 `API key is currently blocked` (xAI account/licence block, not a bad key string) | `XAI_API_KEY` was **left on its old value** rather than overwritten with a blocked key. `X_AI_KEY`, `X_AI_SECONDOP` were already unset. |
| VERCEL AI API KEY | 401 | No `VERCEL*` secret exists; no consumer. |
| HYPERBOLIC "NEW verified" (Dec 4) | 401 | Secret was set to the **older, live** `sk_liv…--EA` instead. |

Also left alone because `dbpasses.txt` holds no working replacement:
`ANTHROPIC_API_KEY` (every Anthropic key in the file is 401) and
`FIREWORKS_API_KEY` (account `zerounderscore-38l8e` is suspended — 412).

## 4. Secrets referenced by workflows but never created

`X_AI_KEY`, `X_AI_SECONDOP` (research-orchestrator), `GH_PAT_AGENTS`
(swarm-sync-v2) and `TOKEN_FOR_PUSH` (sports-betting-refresh) are read by
workflows but do not exist. Three of the four have `||` fallbacks that already
resolve (`github.token`, `secrets.GH_PAT`), so this is harmless; the two XAI
names are not needed while both rotated Grok keys are blocked.

## 5. What this does and does not change

- The AI Tournament pipeline job is gated on
  `vars.AI_TOURNAMENT_PIPELINE_ENABLED == 'true'`, and that variable is
  currently **`false`**. Updated secrets do not restart it; the gate has to be
  flipped deliberately.
- Server-side PHP (`live-monitor/api/*.php`) reads credentials from the host via
  `_lm_cred()`, not from Actions secrets. Only market-data keys are read there
  (`FINNHUB_API_KEY`, `CURRENCY_LAYER_API_KEY`, DB passwords) — no AI keys, so
  no server-side redeploy is needed for this rotation.
- `.openclaude-profile.json` used to carry NVIDIA key material in the **public**
  repo. It has now been scrubbed — see §6.

## 6. Hardcoded NVIDIA key removed from `.openclaude-profile.json`

`.openclaude-profile.json` is tracked in the public
`findtorontoevents_antigravity.ca` repo and held the NVIDIA NIM credential in
three fields. Two distinct strings were present, and **both were malformed**:

| Field | Stored value | Problem |
|---|---|---|
| `OPENAI_AUTH_HEADER`, `OPENAI_API_KEY` | `nvapi--Xdli…0pkX` | double dash after the prefix — not a usable token |
| `OPENAI_AUTH_HEADER_VALUE` | `Bearer nvapi-nvapi-Xt0Of…JRBS` | prefix duplicated — not a usable token |

The well-formed token behind the second one (`nvapi-Xt0Of…JRBS`, `dbpasses.txt`
lines 168/579) is the credential that actually authenticates.

**Verification note:** the earlier "alive, 200" claim about this file was wrong
methodologically. `GET /v1/models` on `integrate.api.nvidia.com` returns **200
for a garbage bearer token**, so it proves nothing about auth. Re-probed with a
real completion (`POST /v1/chat/completions`, `minimaxai/minimax-m3.1-flash`),
the `dbpasses.txt` token returns **200** — that is the live key. The two strings
inside the profile file are dead as stored, because of the prefix damage.

Actions taken:

1. `NVIDIA_API_KEY` created in `findtorontoevents_antigravity.ca` Actions
   secrets (2026-12-05T10:41:24Z) holding the well-formed live token.
2. All three key fields in `.openclaude-profile.json` replaced with
   `${NVIDIA_API_KEY}` placeholders (`Bearer ${NVIDIA_API_KEY}` for the header
   value), preserving the file's structure, base URL, model and auth scheme.

Still outstanding, and not fixable from here:

- The key itself is **unchanged** — it was live before this commit and is live
  now. Removing the literal from `HEAD` does not revoke it; only rotating it at
  NVIDIA's console does. Anything that read the public file before this commit
  may still hold the string.
- The same file, same two literals, still exists in the private
  `…-archive-2026-05-23` repo (`587` bytes). It was left untouched — that repo is
  an archival snapshot — so it has to be rotated or scrubbed there separately.
- History is not rewritten: the literal remains reachable in earlier commits of
  the public repo. Rotation is what actually closes that.
