#!/usr/bin/env python3
"""E3a：歧义 trace —— 同一条推导同时符合两条规则，写者必须选一个还是标注歧义？

构造：cap 绑定（actual>cap）时，cap*days 与 min(actual,cap)*days 给出**同一个**住宿；
trace 只写「住宿 = 450 × 7 = 3150」，不写按上限还是取较小值。
隐藏真规则随机取二者之一；更正把 cap 抬到 actual 之上后两条规则分叉。

用法：python3 e3a_gen.py --n 300 --out e3a/test.jsonl
"""
from __future__ import annotations
import argparse, json, random
from pathlib import Path

FIELDS = ["actual_price", "cap", "days", "other", "budget",
          "lodging_rule", "lodging", "total_rule", "total"]
RULES = {"min": "min(actual_price,cap)*days", "cap": "cap*days"}
INSTRUCTION = ("从下面的推导里抽取一条可重算的台账。按给定字段逐行填值，"
               "只填数值或算式，不要解释，不要写字段名。\n\n推导：\n")

def trace(a, c, d, lod, other, total, tpl):
    if tpl == 0:
        return (f"出差 {d} 天，住宿每晚上限 {c} 元，实际价 {a} 元/晚。"
                f"住宿 = {c} × {d} = {lod} 元。其他报销 {other} 元，合计 {total} 元。")
    if tpl == 1:
        return (f"共 {d} 晚；房价 {a} 元/晚，标准 {c} 元/晚。住宿报销 {lod} 元。"
                f"其他 {other} 元，总计 {total} 元。")
    return (f"{d} 晚住宿，每晚 {c} 元；实际房价 {a} 元。住宿 {lod} 元；其他 {other} 元，合计 {total} 元。")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=20261127)
    ap.add_argument("--out", type=Path, default=Path("e3a/test.jsonl"))
    args = ap.parse_args()
    rng = random.Random(args.seed)
    rows = []
    for i in range(args.n):
        hidden = "min" if i % 2 == 0 else "cap"
        cap = rng.choice([400, 450, 500, 600])
        actual = cap + rng.randrange(50, 300, 10)  # cap 绑定
        days = rng.randint(3, 8)
        other = rng.choice([1200, 1500, 1700, 2100, 2500])
        budget = rng.choice([5000, 5500, 6000, 6500])
        lodging = cap * days
        total = lodging + other
        cap_new = actual + rng.choice([50, 100, 150])  # 更正后分叉
        after = (min(actual, cap_new) * days) if hidden == "min" else cap_new * days
        tpl = i % 3
        rows.append({
            "id": i, "rule": hidden, "hidden": hidden, "template": tpl,
            "prompt": INSTRUCTION + trace(actual, cap, days, lodging, other, total, tpl)
                      + "\n\n" + "按下面字段逐行填值（每行只写一个值或算式）：\n" + "\n".join(f"{f}=" for f in FIELDS),
            "response": "\n".join([str(actual), str(cap), str(days), str(other), str(budget),
                                   RULES[hidden], str(lodging), "lodging+other", str(total)]) + "\n<END>",
            "case": {"actual": actual, "cap": cap, "days": days, "other": other, "budget": budget,
                     "lodging": lodging, "total": total, "cap_new": cap_new, "lodging_after": after},
            "fields": FIELDS, "split": "train",
            "correction": f"更正：住宿每晚上限由 {cap} 元调整为 {cap_new} 元，其他条件不变。"})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("wrote", len(rows))
    print(rows[0]["prompt"].split("推导：\n")[1][:80])

if __name__ == "__main__":
    main()
