#!/usr/bin/env python3
"""E3d：更正改动「天数」而不是上限——这样任何规则的真答案都会变，抄原答案必错。

规则三组：min(actual,cap)*days、cap*days、actual_price*days（第三组是训练分布外的零样本规则）。
写者只写更正前的台账，所以不需要重训；更正发生在读的时候。

用法：python3 e3d_gen.py --n 400 --out e3d/test.jsonl
"""
from __future__ import annotations
import argparse, json, random
from pathlib import Path

FIELDS = ["actual_price", "cap", "days", "other", "budget",
          "lodging_rule", "lodging", "total_rule", "total"]
INSTRUCTION = ("从下面的推导里抽取一条可重算的台账。按给定字段逐行填值，"
               "只填数值或算式，不要解释，不要写字段名。\n\n推导：\n")
RULES = {"min": "min(actual_price,cap)*days", "cap": "cap*days", "actual": "actual_price*days"}

def rate_term(rule, a, c):
    return {"min": min(a, c), "cap": c, "actual": a}[rule]

def trace(rule, a, c, d, lod, other, total, tpl):
    if rule == "min":
        w = {0: f"住宿每晚上限 {c} 元，实际价 {a} 元/晚，出差 {d} 天。住宿 = min({a}, {c}) × {d} = {lod} 元。",
             1: f"差旅 {d} 天；酒店实际 {a} 元/晚，{c} 元封顶，按较低者算住宿 {lod} 元。",
             2: f"上限 {c} 元/晚，实际 {a} 元/晚，共 {d} 晚；取较小值乘天数得住宿 {lod} 元。"}[tpl]
    elif rule == "cap":
        w = {0: f"住宿每晚上限 {c} 元，实际价 {a} 元/晚，出差 {d} 天。按上限计：住宿 = {c} × {d} = {lod} 元。",
             1: f"差旅 {d} 天；酒店实际 {a} 元/晚，住宿按 {c} 元/晚上限报销 {lod} 元。",
             2: f"共 {d} 晚，实际房价 {a} 元，每晚按上限 {c} 元计，住宿 {lod} 元。"}[tpl]
    else:
        w = {0: f"住宿每晚上限 {c} 元，但本单按实际价 {a} 元/晚据实报销、不设上限；{d} 晚住宿 = {lod} 元。",
             1: f"每晚上限 {c} 元在本单不适用：按实际价 {a} 元/晚据实报销 {d} 晚，住宿 {lod} 元。",
             2: f"共 {d} 晚；上限 {c} 元，但住宿不封顶，按实际房价 {a} 元/晚计，住宿 {lod} 元。"}[tpl]
    return w + f" 其他报销 {other} 元，合计 {total} 元。"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--seed", type=int, default=20261125)
    ap.add_argument("--out", type=Path, default=Path("e3d/test.jsonl"))
    args = ap.parse_args()
    rng = random.Random(args.seed)
    rules = ["min", "cap", "actual"]
    rows = []
    for i in range(args.n):
        rule = rules[i % 3]
        cap = rng.choice([400, 450, 500, 600])
        actual = cap + rng.randrange(50, 300, 10) if rule != "actual" else rng.choice([cap + 80, cap + 150, cap - 60])
        days = rng.randint(4, 8)
        d_new = days - 2 if days >= 6 else days + 2
        other = rng.choice([1200, 1500, 1700, 2100, 2500])
        budget = rng.choice([5000, 5500, 6000, 6500])
        term = rate_term(rule, actual, cap)
        lodging = term * days
        total = lodging + other
        after = term * d_new
        assert after != lodging
        tpl = i % 3
        rows.append({
            "id": i, "rule": rule, "template": tpl,
            "prompt": INSTRUCTION + trace(rule, actual, cap, days, lodging, other, total, tpl)
                      + "\n\n" + "按下面字段逐行填值（每行只写一个值或算式）：\n" + "\n".join(f"{f}=" for f in FIELDS),
            "response": "\n".join([str(actual), str(cap), str(days), str(other), str(budget),
                                   RULES[rule], str(lodging), "lodging+other", str(total)]) + "\n<END>",
            "case": {"actual": actual, "cap": cap, "days": days, "other": other, "budget": budget,
                     "lodging": lodging, "total": total, "days_new": d_new, "lodging_after": after,
                     "rule": RULES[rule]},
            "fields": FIELDS, "split": "train",
            "correction": f"更正：出差天数由 {days} 天改为 {d_new} 天，其他条件不变。"})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("wrote", len(rows))
    print(rows[0]["prompt"][-120:]); print(rows[0]["response"]); print("CORR:", rows[0]["correction"])

if __name__ == "__main__":
    main()
