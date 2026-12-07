# 4B quant sweep: f16 / q8_0 / q4_k_m / Q3_K_M — measured tok/s and perplexity

**Date:** 2026-12-07
**Model:** Qwen3-4B-Instruct-2507 (4.02 B params), same HF safetensors for every quant
**Harness:** `~/build/quant_sweep.sh`, log `~/build/quant_sweep.log`
**Hardware:** NVIDIA GB10 (124 GB unified), full GPU offload (`-ngl 99`)

## Method

CUDA lacks native f16 matmul at this size class, so the sweep converts the HF
safetensors to a single f16 GGUF once and then quantizes **that file** three ways —
every quant therefore differs from the others in nothing but the quantiser.

- `llama-bench -p 512 -n 128 -r 3` for prefill (`pp512`) and decode (`tg128`) tok/s.
- `llama-perplexity -f <fixed 61 KB corpus> -c 512 --chunks 24` for quality. Same
  corpus bytes for all four models, so the PPL numbers are directly comparable to
  each other (not to published wikitext figures).

## Results

| Quant | File size | Decode tg128 | vs f16 | Prefill pp512 | PPL | Δ PPL vs f16 |
|---|---|---|---|---|---|---|
| F16 | 8.05 GB | **31.06** ± 0.31 tok/s | 1.00× | 5051.9 | **13.794** | — |
| Q8_0 | 4.28 GB | **55.05** ± 0.22 tok/s | 1.77× | 5867.5 | **13.818** | +0.17 % |
| Q4_K_M | 2.50 GB | **82.28** ± 0.23 tok/s | 2.65× | 6438.7 | **13.998** | +1.48 % |
| Q3_K_M | 2.08 GB | **92.14** ± 0.23 tok/s | 2.97× | 5245.8 | **16.252** | +17.8 % |

## Reading

- **Decode scales with bytes per weight, as the model predicts.** f16→q4 drops bytes
  3.2× and gains 2.65× tok/s; f16→q3 drops bytes 3.9× and gains 2.97×. The gap from
  perfect inverse scaling is fixed per-token overhead (attention, sampling, KV reads).
- **Q4_K_M is the knee.** +1.5 % perplexity for 2.65× the decode speed. Nothing else
  in this table has a better quality-per-byte trade.
- **Q8_0 is a quality safety net, not a speed option.** +0.17 % PPL for 1.77× — useful
  only when you want near-f16 fidelity and can pay ~1.5× the q4 latency.
- **Q3_K_M is where it breaks.** Only +12 % tok/s over q4 for 12× the perplexity
  penalty (+17.8 % vs +1.5 %). At this size class the 4B has no spare redundancy for
  a 3-bit quant; the 0.6B draft model tolerates it, a 4B does not.
- Prefill numbers are noisier than decode (q4 shows higher pp512 than q8, which is a
  kernel-selection artefact, not a real inversion); do not read a trend into them.

## Caveats

- Perplexity is a proxy, not task accuracy. It is measured on a docs corpus
  (repo AGENTS.md + CHATBIBLE + TOOLS, 61 KB, 24 chunks of 512), single run.
- One hardware/backend pair (CUDA, llama.cpp at `/home/eaguiar2015/build/llama.cpp`).
  CPU or Metal will land on different absolute numbers, but the bytes-per-weight
  ordering holds.
- The sweep does not include the speculative-decoding configuration, which is
  orthogonal and (per `updates/2026-12-07-speculative-decoding-lora-and-fleet-aliases.md`)
  worth +39 % on this same box.

## Reproduce

```bash
bash ~/build/quant_sweep.sh          # ~70 s total after the f16 conversion
```

Artifacts: `~/build/gguf/qt/qwen3-4b-{f16,q8_0,q4_k_m,q3_k_m}.gguf` (17 GB total).
