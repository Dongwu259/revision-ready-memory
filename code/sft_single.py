"""单流交错 baseline：Qwen3-1.7B + LoRA SFT，学 <think>/<say> 交替格式。

用法：
  python3 sft_single.py --data /train/dwphoto/dual-stream/data/single_900.jsonl \
      --out /train/dwphoto/dual-stream/ckpt/single-1.7b
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModelForCausalLM, AutoTokenizer


class SFTData(Dataset):
    def __init__(self, rows, tok, max_len):
        self.items = []
        for r in rows:
            p = tok(r["prompt"], add_special_tokens=False).input_ids
            a = tok(r["response"], add_special_tokens=False).input_ids
            ids = (p + a)[:max_len]
            labels = ([-100] * len(p) + a)[:len(ids)]
            if len(ids) >= 8:
                self.items.append({"input_ids": ids, "labels": labels})

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        return self.items[i]


def collate(batch, pad_id):
    L = max(len(b["input_ids"]) for b in batch)
    ids = torch.full((len(batch), L), pad_id, dtype=torch.long)
    lab = torch.full((len(batch), L), -100, dtype=torch.long)
    for i, b in enumerate(batch):
        n = len(b["input_ids"])
        ids[i, :n] = torch.tensor(b["input_ids"])
        lab[i, :n] = torch.tensor(b["labels"])
    return ids, lab


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-1.7B")
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=float, default=3)
    ap.add_argument("--bs", type=int, default=4)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--max-len", type=int, default=512)
    ap.add_argument("--log-every", type=int, default=20)
    args = ap.parse_args()

    tok = AutoTokenizer.from_pretrained(args.model)
    rows = [json.loads(line) for line in Path(args.data).open(encoding="utf-8")]
    rows = [r for r in rows if r["split"] == "train"]
    ds = SFTData(rows, tok, args.max_len)
    print(f"train rows {len(rows)} -> {len(ds)} sequences")

    loader = DataLoader(ds, batch_size=args.bs, shuffle=True,
                        collate_fn=lambda b: collate(b, tok.pad_token_id or tok.eos_token_id))

    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float16).cuda()
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(
        r=8, lora_alpha=16, lora_dropout=0.0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        task_type="CAUSAL_LM", bias="none"))
    model.train()

    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=args.lr, weight_decay=0.01)
    steps = max(1, int(len(loader) * args.epochs))
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=steps)
    scaler = torch.amp.GradScaler("cuda")

    print(f"steps={steps}")
    step, t0, run = 0, time.time(), 0.0
    for epoch in range(math.ceil(args.epochs)):
        for ids, lab in loader:
            if step >= steps:
                break
            ids, lab = ids.cuda(), lab.cuda()
            with torch.amp.autocast("cuda", dtype=torch.float16):
                loss = model(input_ids=ids, labels=lab).loss
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            scaler.step(opt); scaler.update(); opt.zero_grad(set_to_none=True)
            sched.step()
            step += 1
            run += loss.item()
            if step % args.log_every == 0:
                print(f"step {step}/{steps} loss {run/args.log_every:.3f} "
                      f"lr {sched.get_last_lr()[0]:.2e} {(time.time()-t0)/step:.2f}s/step", flush=True)
                run = 0.0

    Path(args.out).mkdir(parents=True, exist_ok=True)
    model.save_pretrained(args.out)
    tok.save_pretrained(args.out)
    print(f"saved adapter -> {args.out}  total {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
