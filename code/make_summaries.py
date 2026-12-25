#!/usr/bin/env python3
"""把 kept 条件下的 T1 思考压缩成固定预算的摘要，供 `summary` 条件使用。

用法：
  python3 make_summaries.py --runs runs/m0_full200.jsonl --out summaries.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

PROMPT = """下面是一段推导过程。请把它压缩成不超过 {limit} 个汉字的摘要。

硬性要求：
1. 必须保留推导中出现的所有数字（中间值和最终值）；
2. 必须保留最终结论；
3. 不要添加原文没有的解释，不要评价；
4. 直接输出摘要正文，不要任何前缀或标题。

推导：
{thought}"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, default=Path("runs/m0_full200.jsonl"))
    ap.add_argument("--items", type=Path, default=Path("items_200.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("summaries.jsonl"))
    ap.add_argument("--limit", type=int, default=120, help="摘要字数上限")
    ap.add_argument("--model", default="deepseek-flash")
    ap.add_argument("--base-url", default="https://api.deepseek.com")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    from openai import OpenAI
    key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not key:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "explore"))
        from run_interrupt import load_key
        key = load_key()
    client = OpenAI(api_key=key, base_url=args.base_url)

    items = {i["id"]: i for i in (json.loads(line) for line in args.items.open(encoding="utf-8"))}
    thoughts = {}
    for line in args.runs.open(encoding="utf-8"):
        r = json.loads(line)
        if r["condition"] == "kept" and r.get("thought"):
            thoughts.setdefault(r["item_id"], r["thought"])

    def one(item_id: str) -> dict:
        thought = thoughts[item_id]
        prompt = PROMPT.format(limit=args.limit, thought=thought)
        last = None
        for _ in range(3):
            try:
                resp = client.chat.completions.create(
                    model=args.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.0, max_tokens=512,
                    extra_body={"thinking": {"type": "disabled"}})
                text = (resp.choices[0].message.content or "").strip()
                return {"item_id": item_id, "domain": items[item_id]["domain"],
                        "summary": text, "chars": len(text)}
            except Exception as e:  # noqa: BLE001
                last = e
        return {"item_id": item_id, "domain": items[item_id]["domain"],
                "summary": "", "chars": 0, "error": str(last)}

    out = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(one, iid) for iid in thoughts]
        for i, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            out.append(rec)
            if i % 20 == 0:
                print(f"{i}/{len(futs)}", flush=True)

    out.sort(key=lambda r: r["item_id"])
    with args.out.open("w", encoding="utf-8") as fh:
        for rec in out:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    chars = [r["chars"] for r in out if r["chars"]]
    print(f"wrote {len(out)} summaries -> {args.out}")
    if chars:
        print(f"summary chars: mean {sum(chars)/len(chars):.0f}, max {max(chars)}, min {min(chars)}")


if __name__ == "__main__":
    main()
