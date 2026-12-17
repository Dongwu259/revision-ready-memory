#!/usr/bin/env python3
"""E20 selector: can a model choose a discriminating probe from a menu?

The item already carries the residual candidate pair and, for each menu question,
what each candidate would answer. We only ask the model to pick a question; the
informative/not label is computed from the candidate pair, not from the gold
rule. This keeps the gold rule out of probe selection, as the review insisted.

Usage:
  python3 e20_select.py --items e20/items.jsonl --out e20/model_menu.jsonl
  python3 e20_select.py --items e20/items.jsonl --policy fixed --out e20/fixed.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "explore"))

NUM = re.compile(r"\d+")


def prompt_for(item: dict, style: str = "desc", cot: bool = False) -> str:
    rules = {r["name"]: r for r in item["rules"]}
    if style == "desc":
        options = "\n".join(f"{i+1}. {rules[n]['desc']}" for i, n in enumerate(item["candidates"]))
    elif style == "expr":
        options = "\n".join(f"{i+1}. {rules[n]['expr']}" for i, n in enumerate(item["candidates"]))
    else:
        options = "\n".join(f"{i+1}. {rules[n]['expr']} = {rules[n]['desc']}"
                            for i, n in enumerate(item["candidates"]))
    qs = "\n".join(f"{q['qid']}. {q['text']}" for q in item["questions"])
    c = item["case0"]
    tail = ("哪一个问题能区分这两条规则？只输出问题编号。")
    if cot:
        tail = ("先分别算出两条候选规则在每个问题上的答案；只有两条候选答案不同的问题才有区分力。"
                "最后单独一行输出：答案：编号。")
    return (
        "你在帮一个记忆系统决定：向用户追问哪一个问题，才能区分当前两条候选规则。\n\n"
        f"第一次观测：实际价 {c['actual']} 元，上限 {c['cap']} 元，出差 {c['days']} 天，"
        f"住宿报销 {c['value']} 元。\n"
        f"当前候选规则：\n{options}\n\n"
        f"可选问题：\n{qs}\n\n"
        + tail
    )


def run_model(items: list[dict], workers: int, style: str = "desc", cot: bool = False) -> list[dict]:
    from openai import OpenAI
    from run_interrupt import load_key

    client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")

    def one(item: dict) -> dict:
        p = prompt_for(item, style, cot)
        resp = client.chat.completions.create(
            model="deepseek-flash",
            messages=[{"role": "user", "content": p}],
            temperature=0.0, max_tokens=(1600 if cot else 8),
            extra_body={"thinking": {"type": "disabled"}})
        text = (resp.choices[0].message.content or "").strip()
        nums = NUM.findall(text)
        m = (nums[-1] if nums else None) if cot else (nums[0] if nums else None)
        qid = int(m) if m else -1
        return {"id": item["id"], "policy": "model", "qid": qid,
                "qtext": next((q["text"] for q in item["questions"] if q["qid"] == qid), None),
                "informative": qid in item["informative"], "raw": text}

    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(one, items))


def run_policy(items: list[dict], policy: str) -> list[dict]:
    rng = random.Random(0)
    rows = []
    for item in items:
        if policy == "fixed":
            qid = 1
        elif policy == "oracle":
            qid = item["informative"][0]
        elif policy == "random":
            qid = rng.choice([q["qid"] for q in item["questions"]])
        else:
            raise SystemExit(policy)
        rows.append({"id": item["id"], "policy": policy, "qid": qid,
                     "informative": qid in item["informative"]})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e20/items.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("e20/model_menu.jsonl"))
    ap.add_argument("--policy", default="model", choices=["model", "fixed", "random", "oracle"])
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--style", default="desc", choices=["desc", "expr", "both"])
    ap.add_argument("--cot", action="store_true")
    ap.add_argument("--shuffle", action="store_true")
    args = ap.parse_args()

    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    if args.shuffle:
        rng = random.Random(0)
        for it in items:
            qs = [dict(q) for q in it["questions"]]
            rng.shuffle(qs)
            for i, q in enumerate(qs, 1):
                q["qid"] = i
            it["questions"] = qs
            it["informative"] = [q["qid"] for q in qs
                                 if len({q["answers"][x] for x in it["candidates"]}) > 1]
    rows = (run_model(items, args.workers, args.style, args.cot) if args.policy == "model"
            else run_policy(items, args.policy))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    ok = sum(bool(r["informative"]) for r in rows)
    print(f"{args.policy}: informative = {ok}/{len(rows)} = {100*ok/len(rows):.1f}%")
    for qid in range(1, 7):
        n = sum(1 for r in rows if r["qid"] == qid)
        print(f"  Q{qid}: {n}")


if __name__ == "__main__":
    main()
