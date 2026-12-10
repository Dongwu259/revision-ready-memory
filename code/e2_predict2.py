#!/usr/bin/env python3
"""E2 v2 推理：按字段骨架生成并解析（只填值，字段名由 prompt 给出）。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

FIELDS = ["actual_price", "cap", "days", "other", "budget",
          "lodging_rule", "lodging", "total_rule", "total"]


def parse(text: str) -> list[str]:
    body = text.split("<END>")[0]
    out = []
    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        if "=" in line:
            line = line.split("=")[-1].strip()
        out.append(line)
        if len(out) == len(FIELDS):
            break
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--adapter", default="")
    ap.add_argument("--base-only", action="store_true", help="只跑基座（对照组）")
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--max-new", type=int, default=80)
    args = ap.parse_args()

    from peft import PeftModel
    tok = AutoTokenizer.from_pretrained(args.model, padding_side="left")
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.float16, device_map="cuda")
    if args.adapter and not args.base_only:
        model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()

    rows = [json.loads(l) for l in args.data.open(encoding="utf-8")]
    out = []
    with torch.no_grad():
        for i in range(0, len(rows), args.bs):
            chunk = rows[i:i + args.bs]
            enc = tok([r["prompt"] for r in chunk], return_tensors="pt", padding=True,
                      truncation=True, max_length=1024).to("cuda")
            gen = model.generate(**enc, max_new_tokens=args.max_new, do_sample=False,
                                 pad_token_id=tok.pad_token_id)
            preds = tok.batch_decode(gen[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
            for r, p in zip(chunk, preds):
                vals = parse(p)
                out.append({"prompt": r["prompt"], "gold": r["response"], "raw": p.strip(),
                            "values": vals, "fields": FIELDS,
                            "gold_values": r["response"].split("<END>")[0].strip().splitlines()})
            print(f"{min(i+args.bs, len(rows))}/{len(rows)}", flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(out)} -> {args.out}")


if __name__ == "__main__":
    main()
