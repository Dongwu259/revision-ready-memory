#!/usr/bin/env python3
"""E20 local-model probe selection (Qwen3-4B, short-answer protocol).

Same menu/prompt as e20_select.py (desc style), but the selector is the local 4B
that the paper uses as reader, not deepseek-flash. This tests whether the
"model can verify with explicit enumeration" result is specific to a strong API
model.

Usage (on the V100):
  python3 e20_local.py --items e20/items_bal.jsonl --model ... --out e20/local4b_desc.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "eval"))
from e20_select import prompt_for  # noqa: E402

NUM = re.compile(r"\d+")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e20/items_bal.jsonl"))
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--bs", type=int, default=4)
    ap.add_argument("--max-new", type=int, default=8)
    ap.add_argument("--cot", action="store_true")
    ap.add_argument("--out", type=Path, default=Path("e20/local4b_desc.jsonl"))
    args = ap.parse_args()

    from lp_local import LocalLM  # noqa: E402

    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    lm = LocalLM(args.model)
    prompts = [prompt_for(it, "desc", args.cot) for it in items]
    msgs = [[{"role": "user", "content": p}] for p in prompts]
    outs = lm.chat_batch(msgs, args.max_new, args.bs)

    rows = []
    for it, text in zip(items, outs):
        nums = NUM.findall(text or "")
        m = (nums[-1] if nums else None) if args.cot else (nums[0] if nums else None)
        qid = int(m) if m else -1
        rows.append({"id": it["id"], "policy": "local4b", "qid": qid,
                     "informative": qid in it["informative"], "raw": (text or "")[:500]})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    ok = sum(bool(r["informative"]) for r in rows)
    print(f"local4b informative = {ok}/{len(rows)} = {100*ok/len(rows):.1f}%")


if __name__ == "__main__":
    main()
