# Box-local model routing defaults + promotion pre-flight (2026-12-07)

Two related problems, one fix each.

1. "Set `granite4:micro` as the small/fast default" had no place to land: **Ollama has no
   global default-model setting**, and every script in the repo hardcodes its own model
   string. There was no single answer to "which local model does this box use for a small
   job?"
2. "Gate a model before promoting it" had a gate but no decision layer. The gate reports
   `USABLE` / `BUILD-READY`; nothing turned that into a pass/fail for a specific role.

Both now read one file: [`config/local_model_routing.json`](../config/local_model_routing.json).

---

## 1. The routing policy

`config/local_model_routing.json` is the single source of truth. Two roles:

| role | model | footprint | measured | knowledge | code | tier |
|---|---|---:|---:|---:|---:|---|
| **`small_fast`** (default) | `granite4:micro` | **2.10 GB** | 118.7 tok/s | 11/16 | 24/27 | BUILD-READY |
| **`heavy_code`** | `qwen3-coder:30b-top6` | 18.56 GB | 114.8 tok/s | 15/16 | 27/27 | BUILD-READY |

`default_role` is `small_fast`. That is the deliberate choice: an unspecified local call
gets the model that costs 2.10 GB, not 18.56 GB. Heavy coding is opt-in by role name, not
by hoping the caller remembered to ask for the big model.

Why these two, and not the taller-quality stock tag:

* `granite4:micro` is the **only sub-3 GB model** measured to clear BUILD-READY on gate v2 —
  strict JSON, both format checks, needle recovered, no degeneracy — at 2.10 GB against
  18.56 GB, an **8.8×** resident-memory reduction for 4 knowledge items and 3 code asserts.
* `qwen3-coder:30b-top6` is the same 18.56 GB blob as the stock 8-expert tag with
  **+15.2 %** throughput (99.6 → 114.8 tok/s) and still **27/27** executed asserts. The
  stock `qwen3-coder:30b` is retained only as the 16/16-knowledge option; it is not a role.

The config also carries `use_for` / `not_for` per role and a `rejected` map, so the next
person does not have to re-derive why `llama3.2:1b` (209 tok/s) is not the fast default:
5/16 knowledge and 22/27 code, wrong on arithmetic. The map now also records the three
large-total/small-active MoEs measured for §9 of the research report — including
`qwen3.5:35b-a3b`, which ties top-6 on quality but is dominated on both memory and speed.

### Update — third role `balanced`, and `api_consult` wired in

Two additions after the first pass, both from the follow-up measurements in
`updates/2026-12-07-smaller-models-heretic-and-speculative-decoding.md`:

* **`balanced` → `qwen3:4b-instruct-2507-q4_K_M`** (3.3 GB; 94.3 tok/s; composite **91.5**,
  12/16 knowledge, 25/27 code, format 2/2, strict JSON, **3 tokens / 0.06 s per answer**). It beats
  `granite4:micro` on every capability axis, but the default stays `granite4:micro` because that
  one was chosen for memory-constrained work, is smaller, and is faster. Role choice is the
  operator's; the config just records what each option costs.
* **`tools/swarm/api_consult.py`** resolves its local default through
  `tools/local_model_defaults.py` instead of the old hardcoded `llama3.2:3b`. Precedence is
  unchanged: `--model` → `OLLAMA_LOCAL_MODEL` → `OLLAMA_MODEL` → routed default → `llama3.2:3b`
  (last resort, for machines with no routing config). Verified by capturing the argv:
  `['ollama', 'run', 'granite4:micro', ...]`, and with `OLLAMA_LOCAL_MODEL=llama3.2:3b` still
  winning.

### Reading it

```bash
python3 tools/local_model_defaults.py                  # granite4:micro
python3 tools/local_model_defaults.py --role heavy_code # qwen3-coder:30b-top6
python3 tools/local_model_defaults.py --list           # table of every role
python3 tools/local_model_defaults.py --check          # also confirm it is installed
python3 tools/local_model_defaults.py --json --role small_fast
```

Exit codes: `0` ok, `1` unknown role, `2` config missing/invalid, `3` `--check` failed.
Scripts should call this instead of hardcoding a name, so promoting a model is a config
edit plus a passing pre-flight rather than a grep across the repo.

### Through the LiteLLM proxy

`litellm_config.yaml` gained two aliases in a hand-managed `local-box-routing` block
(outside the `ollama-cloud-autosync` markers, which are script-owned):

```yaml
local-small  -> ollama_chat/granite4:micro        @ http://localhost:11434
local-heavy  -> ollama_chat/qwen3-coder:30b-top6  @ http://localhost:11434
```

Anything that already speaks OpenAI-compatible calls at the proxy can now ask for
`local-small` / `local-heavy` and never learn a tag name.

---

## 2. The promotion pre-flight

[`tools/model_promotion_preflight.py`](../tools/model_promotion_preflight.py) runs the
existing quality gate on a candidate and compares the result to the **role's** thresholds
from the routing config. It re-implements no scoring: the gate measures, this decides.

```bash
# measure a candidate against the small/fast bar
python3 tools/model_promotion_preflight.py --model granite4:micro --role small_fast

# judge an existing gate run (no model time — useful in review/CI)
python3 tools/model_promotion_preflight.py --model granite4:micro --role small_fast \
  --gate-json reports/localmodelbench_2026-12-07/gate_v2_smart1b.json

# see what the heavy-code bar actually demands
python3 tools/model_promotion_preflight.py --model granite4:micro --role heavy_code
```

Thresholds per role (stored in the config, not in the script):

| role | tier ≥ | tok/s ≥ | knowledge ≥ | code ≥ | json | needle | footprint ≤ |
|---|---:|---:|---:|---:|---:|---:|---:|
| `small_fast` | USABLE | 60 | 8/16 | 20/27 | 1 | ✓ | 4.0 GB |
| `heavy_code` | BUILD-READY | 80 | 13/16 | 27/27 | 1 | ✓ | 24.0 GB |

Fails are unconditional on: any degeneracy flag, any gate veto, or a gate error.

The pre-flight is a **floor, not a ranking**. `qwen3.5:35b-a3b` passes the `heavy_code`
thresholds (87.9 tok/s, 15/16, 27/27, 22 GB ≤ 24 GB) and is still the wrong choice, because
the incumbent `qwen3-coder:30b-top6` matches its quality at 114.8 tok/s in 18.56 GB. A pass
means "safe to run for this role", not "better than what is there now" — replacing a role's
model stays a human decision against the incumbent's measured row.

Exit codes: `0` PASS, `1` FAIL, `2` usage/config error, `3` gate could not run.

### Verified behaviour

Run against the real `gate_v2_smart1b.json` result set:

```
pre-flight: granite4:micro -> role small_fast (thresholds: USABLE, 60.0 tok/s, knowledge >=8, code >=20)
| check | got | needs | ok |
| tier | BUILD-READY | >=USABLE | PASS |
| tok_s | 118.7 | >=60.0 | PASS |
| knowledge | 11/16 | >=8 | PASS |
| code | 24/27 | >=20 | PASS |
| json | 1 | >=1 | PASS |
| needle | 1 | >=1 | PASS |
| footprint_gb | 2.1 | <=4.0 | PASS |
PASS - every threshold met            (exit 0)
```

Same model, wrong role — the check must not be a rubber stamp:

```
pre-flight: granite4:micro -> role heavy_code (thresholds: BUILD-READY, 80.0 tok/s, knowledge >=13, code >=27)
| knowledge | 11/16 | >=13 | FAIL |
| code | 24/27 | >=27 | FAIL |
FAIL - failed: knowledge, code        (exit 1)
```

So `granite4:micro` is the correct small/fast default and is genuinely not a heavy coder,
which is exactly the distinction the roles exist to make.

---

## 3. What was verified

| check | result |
|---|---|
| `local_model_defaults.py` default role | `granite4:micro`, exit 0 |
| `--role heavy_code` | `qwen3-coder:30b-top6`, exit 0 |
| `--list` | both roles with measured numbers |
| `--check` | `granite4:micro (2.1 GB on disk, role small_fast)`, exit 0 |
| unknown role | exit 1, lists known roles |
| pre-flight, `granite4:micro` @ `small_fast` | PASS, exit 0 |
| pre-flight, `granite4:micro` @ `heavy_code` | FAIL (knowledge, code), exit 1 |
| `litellm_config.yaml` parses | yes, 137 entries, `local-small`/`local-heavy` present, no new duplicate names |

Not verified: `local-small` / `local-heavy` were not exercised through a running LiteLLM
proxy. The YAML parses and the entries mirror the existing `ollama_chat` pattern in the same
file, but no end-to-end request was made through the proxy.

---

## 4. Changing a default

1. Put the candidate in the role's `model` field **temporarily** (or pass it as `--model`).
2. Run the pre-flight. It must exit 0.
3. Move the model, update `measured`, and regenerate the gate report JSON.
4. Mirror the tag into the `local-box-routing` block of `litellm_config.yaml`.
5. Commit the config, the gate report and this run.

Do not promote on tok/s alone — that is how `llama3.2:1b` (209 tok/s) would have become the
default at 5/16 knowledge.
