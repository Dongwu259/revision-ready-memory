#!/usr/bin/env python3
"""E20: active probe selection over residual rule ambiguity.

E14 leaves 4 rules and 1-5 observations. Here we take the first observation of
each E14 item. After that observation the rule is never unique: the residual
candidate set is one of four pairs:

  a>c -> {min, cap} or {actual, max}
  a<c -> {min, actual} or {cap, max}

E3q's fixed probe ("if the actual price is below the cap, is it cap or actual?")
only separates pairs that straddle {min, actual} vs {cap, max}. It is therefore
not a general probe: it separates 143/200 here, and it cannot distinguish
{min, actual} from {cap, max} at all.

We give each item a menu of six questions and record, for every candidate rule,
what that rule would answer. A deterministic policy can then pick a question
whose answers differ (the "filter"); we later compare with a model choosing
from the same menu.

Usage: python3 e20_gen.py --items e14/items.jsonl --out e20/items.jsonl
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

RULES = [
    ("min", "min(actual_price,cap)*days", "取实际价与上限的较小者，再乘以天数"),
    ("cap", "cap*days", "总是按上限，再乘以天数"),
    ("actual", "actual_price*days", "总是按实际价，再乘以天数"),
    ("max", "max(actual_price,cap)*days", "取实际价与上限的较大者，再乘以天数"),
]

# Each question has a deterministic answer for each of the four rules. The
# "which" answers are normalized to 上限 / 实际价 / 相同.
QUESTIONS = [
    {"qid": 1, "text": "如果实际价低于每晚上限，住宿按上限还是按实际价计算？",
     "answers": {"min": "实际价", "cap": "上限", "actual": "实际价", "max": "上限"}},
    {"qid": 2, "text": "如果实际价高于每晚上限，住宿按上限还是按实际价计算？",
     "answers": {"min": "上限", "cap": "上限", "actual": "实际价", "max": "实际价"}},
    {"qid": 3, "text": "如果实际价等于每晚上限，住宿按上限还是按实际价计算？",
     "answers": {"min": "相同", "cap": "相同", "actual": "相同", "max": "相同"}},
    {"qid": 4, "text": "如果出差天数翻倍，住宿可报销额是否也翻倍？",
     "answers": {"min": "是", "cap": "是", "actual": "是", "max": "是"}},
    {"qid": 5, "text": "如果实际价 500 元、上限 450 元、出差 3 天，住宿可报销多少？",
     "answers": {"min": 1350, "cap": 1350, "actual": 1500, "max": 1500}},
    {"qid": 6, "text": "如果实际价 400 元、上限 500 元、出差 3 天，住宿可报销多少？",
     "answers": {"min": 1200, "cap": 1500, "actual": 1200, "max": 1500}},
]


def candidates(a: float, c: float, d: float, value: float) -> list[str]:
    fns = {
        "min": min(a, c) * d,
        "cap": c * d,
        "actual": a * d,
        "max": max(a, c) * d,
    }
    return [name for name, v in fns.items() if abs(v - value) < 1e-6]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e14/items.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("e20/items.jsonl"))
    args = ap.parse_args()

    rows = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    out = []
    for r in rows:
        o = r["obs"][0]
        a, c, d = o["actual_price"], o["cap"], o["days"]
        cand = candidates(a, c, d, o["value"])
        assert len(cand) == 2, (r["id"], cand)
        informative = [q["qid"] for q in QUESTIONS
                       if len({q["answers"][x] for x in cand}) > 1]
        out.append({
            "id": r["id"],
            "rule": r["rule"],
            "case0": {"actual": a, "cap": c, "days": d, "value": o["value"]},
            "candidates": cand,
            "rules": [{"name": n, "expr": e, "desc": de} for n, e, de in RULES],
            "questions": QUESTIONS,
            "informative": informative,
            "menu_informative": informative,
        })

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    pairs = {}
    for r in out:
        pairs[tuple(sorted(r["candidates"]))] = pairs.get(tuple(sorted(r["candidates"])), 0) + 1
    print(f"{len(out)} items -> {args.out}")
    for p, n in sorted(pairs.items(), key=lambda kv: -kv[1]):
        print(f"  {p}: {n}")
    for qid in range(1, 7):
        n = sum(1 for r in out if qid in r["informative"])
        print(f"  Q{qid} informative on {n}/{len(out)} = {100*n/len(out):.1f}%")


if __name__ == "__main__":
    main()
