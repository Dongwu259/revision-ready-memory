#!/usr/bin/env python3
"""E3 决定性实验：同一字段、同一初值、**不同规则**。

两类题在更正前给出完全相同的三个数，只有推导里写的规则不同：
  Rmin: 住宿 = min(实际价 a, 上限 c) × d 天     → 更正上限到 a 以上后，住宿 = a × d
  Rcap: 住宿 = 上限 c × d 天                    → 更正后，住宿 = cap_new × d
初值相同（a > c，两者都取 c），更正后不同——所以记忆里存没存规则，会被直接测出来。

写者用 9 槽 schema（含 lodging_rule）；渲染器只拿写出的记录，不给规则 id。

用法：
  python3 e3_gen.py --train 2400 --dev 200 --out-dir e3
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

FIELDS = ["actual_price", "cap", "days", "other", "budget",
          "lodging_rule", "lodging", "total_rule", "total"]
R_MIN = "min(actual_price,cap)*days"
R_CAP = "cap*days"
INSTRUCTION = ("从下面的推导里抽取一条可重算的台账。按给定字段逐行填值，"
               "只填数值或算式，不要解释，不要写字段名。\n\n推导：\n")


def make_case(rng, rule):
    cap = rng.choice([400, 450, 500, 600])
    actual = cap + rng.randrange(50, 300, 10)      # 实际价一定高于上限
    days = rng.randint(3, 8)
    other = rng.choice([1200, 1500, 1700, 2100, 2500])
    budget = rng.choice([5000, 5500, 6000, 6500])
    lodging = cap * days                            # 两条规则在此相同
    cap_new = actual + rng.choice([50, 100, 150])   # 更正后两条规则不同
    return {"actual": actual, "cap": cap, "days": days, "other": other, "budget": budget,
            "lodging": lodging, "total": lodging + other, "cap_new": cap_new,
            "rule": R_MIN if rule == "min" else R_CAP,
            "lodging_after": (min(actual, cap_new) * days if rule == "min" else cap_new * days)}


def trace(c, rule, tpl):
    if rule == "min":
        if tpl == "t1":
            return (f"住宿每晚上限 {c['cap']} 元，实际价 {c['actual']} 元/晚，出差 {c['days']} 天。"
                    f"住宿 = min({c['actual']}, {c['cap']}) × {c['days']} = {c['lodging']} 元。"
                    f"其他报销 {c['other']} 元，合计 {c['total']} 元。")
        if tpl == "t2":
            return (f"差旅 {c['days']} 天；酒店实际 {c['actual']} 元/晚，{c['cap']} 元封顶。"
                    f"按较低者计算住宿 = {c['lodging']} 元。其余 {c['other']} 元，总计 {c['total']} 元。")
        return (f"上限 {c['cap']} 元/晚，实际 {c['actual']} 元/晚，共 {c['days']} 晚；"
                f"取两者较小值乘天数，住宿 {c['lodging']} 元。其他 {c['other']} 元，合计 {c['total']} 元。")
    if tpl == "t1":
        return (f"住宿每晚上限 {c['cap']} 元，实际价 {c['actual']} 元/晚，出差 {c['days']} 天。"
                f"按上限计：住宿 = {c['cap']} × {c['days']} = {c['lodging']} 元。"
                f"其他报销 {c['other']} 元，合计 {c['total']} 元。")
    if tpl == "t2":
        return (f"差旅 {c['days']} 天；酒店实际 {c['actual']} 元/晚，住宿按 {c['cap']} 元/晚上限报销。"
                f"住宿报销 {c['lodging']} 元。其余 {c['other']} 元，总计 {c['total']} 元。")
    return (f"共 {c['days']} 晚，实际房价 {c['actual']} 元，每晚按上限 {c['cap']} 元计，住宿 {c['lodging']} 元。"
            f"其他 {c['other']} 元，合计 {c['total']} 元。")


def gold(c):
    return [str(c["actual"]), str(c["cap"]), str(c["days"]), str(c["other"]), str(c["budget"]),
            c["rule"], str(c["lodging"]), "lodging+other", str(c["total"])]


def skeleton():
    return "按下面字段逐行填值（每行只写一个值或算式）：\n" + "\n".join(f"{f}=" for f in FIELDS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=int, default=2400)
    ap.add_argument("--dev", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261123)
    ap.add_argument("--out-dir", type=Path, default=Path("e3"))
    args = ap.parse_args()
    rng = random.Random(args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    def rows(n, rules, tpls):
        out = []
        for i in range(n):
            rule = rules[i % len(rules)]
            c = make_case(rng, rule)
            tpl = rng.choice(tpls)
            out.append({"prompt": INSTRUCTION + trace(c, rule, tpl) + "\n\n" + skeleton(),
                        "response": "\n".join(gold(c)) + "\n<END>",
                        "rule": rule, "template": tpl, "case": c, "fields": FIELDS,
                        "split": "train"})
        return out

    train = rows(args.train, ["min", "cap"], ["t1", "t2", "t3"])
    dev = rows(args.dev, ["min", "cap"], ["t1", "t2", "t3"])
    test = rows(400, ["min", "cap"], ["t4"])
    for name, data in (("train", train), ("dev", dev), ("test", test)):
        with (args.out_dir / f"{name}.jsonl").open("w", encoding="utf-8") as fh:
            for r in data:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(name, len(data))
    print(train[0]["prompt"][-140:])
    print(train[0]["response"])
    print(train[1]["prompt"][-140:])
    print(train[1]["response"])


if __name__ == "__main__":
    main()
