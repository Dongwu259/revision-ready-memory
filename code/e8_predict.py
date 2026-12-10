#!/usr/bin/env python3
"""E8：运行修订器（local 4B）在数据集上，生成预测台账。"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore", ROOT.parent / "eval", ROOT / "eval", ROOT / "code" / "eval"):
    if cand.exists(): sys.path.insert(0, str(cand))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--max-new", type=int, default=160)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    from lp_local import LocalLM
    lm = LocalLM(args.model)
    if args.adapter:
        from peft import PeftModel
        lm.model = PeftModel.from_pretrained(lm.model, args.adapter)
    items = [json.loads(l) for l in args.data.open(encoding="utf-8")]
    outs = lm.text_batch([it["prompt"] for it in items], args.max_new, args.bs)
    with args.out.open("w") as fh:
        for it, out in zip(items, outs):
            fh.write(json.dumps({"id": it.get("chain", it.get("id")), "family": it["family"],
                                 "step": it.get("step"), "raw": out}, ensure_ascii=False) + "\n")
    print("wrote", len(outs), "->", args.out)

if __name__ == "__main__":
    main()
