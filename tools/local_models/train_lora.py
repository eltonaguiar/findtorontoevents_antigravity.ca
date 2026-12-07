#!/usr/bin/env python3
"""LoRA-tune a small instruct model on the synthetic arithmetic set.

Follows the consumer-GPU recipe in arXiv 2607.18266 (LoRA on synthetic
augmented arithmetic) rather than full fine-tuning: rank 32 on all linear
projections, 1 epoch, cosine LR, bf16, response-only loss.

    python3 train_lora.py --model Qwen/Qwen3-4B-Instruct-2507 \
        --data train.jsonl --out adapter_qwen3_4b_arith

VRAM/RAM: the 4B in bf16 is ~8 GB of weights; LoRA adds <1 GB of grads on this
box's unified memory, so it fits with room to spare.
"""
from __future__ import annotations

import argparse
import json
import os
import time

import torch
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import LoraConfig, get_peft_model


class SFT(Dataset):
    def __init__(self, path, tok, max_len):
        self.rows = [json.loads(l) for l in open(path) if l.strip()]
        self.tok = tok
        self.max_len = max_len

    def __len__(self):
        return len(self.rows)

    def _ids(self, msgs, add_generation_prompt):
        enc = self.tok.apply_chat_template(
            msgs, tokenize=True, add_generation_prompt=add_generation_prompt,
            enable_thinking=False)
        # transformers 5.x hands back a BatchEncoding; 4.x a list of ids
        if hasattr(enc, "input_ids"):
            v = enc.input_ids
        elif isinstance(enc, dict):
            v = enc["input_ids"]
        else:
            v = getattr(enc, "ids", enc)
        if hasattr(v, "tolist"):
            v = v.tolist()
        if v and isinstance(v[0], (list, tuple)):
            v = v[0]
        return [int(x) for x in v]

    def __getitem__(self, i):
        msgs = self.rows[i]["messages"]
        prompt_ids = self._ids(msgs[:1], True)
        full_ids = self._ids(msgs, False)
        full_ids = full_ids[: self.max_len]
        labels = list(full_ids)
        n_prompt = min(len(prompt_ids), len(full_ids))
        for j in range(n_prompt):          # only score the answer tokens
            labels[j] = -100
        pad = self.max_len - len(full_ids)
        ids = full_ids + [self.tok.pad_token_id] * pad
        return {
            "input_ids": torch.tensor(ids),
            "labels": torch.tensor(labels + [-100] * pad),
            "attention_mask": torch.tensor([1] * len(full_ids) + [0] * pad),
        }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-4B-Instruct-2507")
    ap.add_argument("--data", default="train.jsonl")
    ap.add_argument("--out", default="adapter_qwen3_4b_arith")
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--bs", type=int, default=8)
    ap.add_argument("--accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--max-len", type=int, default=192)
    args = ap.parse_args()

    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device={dev}", flush=True)
    tok = AutoTokenizer.from_pretrained(args.model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        args.model, dtype=torch.bfloat16 if dev == "cuda" else torch.float32,
        device_map=dev)
    model.config.use_cache = False

    cfg = LoraConfig(
        r=args.rank, lora_alpha=args.rank * 2, lora_dropout=0.05,
        bias="none", task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"],
    )
    model = get_peft_model(model, cfg)
    model.print_trainable_parameters()

    ds = SFT(args.data, tok, args.max_len)
    dl = DataLoader(ds, batch_size=args.bs, shuffle=True, drop_last=True)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],
                            lr=args.lr, weight_decay=0.0)
    total = int(len(dl) * args.epochs)
    sched = torch.optim.lr_scheduler.OneCycleLR(
        opt, max_lr=args.lr, total_steps=max(1, total // args.accum), pct_start=0.05)
    print(f"examples={len(ds)} steps/epoch={len(dl)} total_opt_steps={total // args.accum}",
          flush=True)

    model.train()
    step = 0
    t0 = time.time()
    for ep in range(int(args.epochs) + 1):
        for batch in dl:
            batch = {k: v.to(dev) for k, v in batch.items()}
            loss = model(**batch).loss / args.accum
            loss.backward()
            if (step + 1) % args.accum == 0:
                torch.nn.utils.clip_grad_norm_(
                    [p for p in model.parameters() if p.requires_grad], 1.0)
                opt.step()
                opt.zero_grad(set_to_none=True)
                try:
                    sched.step()
                except ValueError:
                    pass
                if (step // args.accum) % 20 == 0:
                    print(f"  step {step}/{total} loss {loss.item() * args.accum:.4f} "
                          f"lr {opt.param_groups[0]['lr']:.2e} "
                          f"{time.time() - t0:.0f}s", flush=True)
            step += 1
            if step >= total:
                break
        if step >= total:
            break

    os.makedirs(args.out, exist_ok=True)
    model.save_pretrained(args.out)
    tok.save_pretrained(args.out)
    print(f"saved adapter -> {args.out} in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
