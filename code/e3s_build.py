#!/usr/bin/env python3
"""E3s：训练写者输出「规则集合」——明确 trace 给单规则，歧义 trace 给两规则集合。"""
from __future__ import annotations
import json, random
from pathlib import Path

SET_STR = "min(actual_price,cap)*days | cap*days"

def load(p):
    return [json.loads(l) for l in open(p, encoding="utf-8")]

def main():
    rng = random.Random(20261129)
    unamb = load("e3m/train.jsonl")          # 2400 条，单规则
    amb = load("e3a/train_amb.jsonl")        # 1000 条，歧义
    test_un = load("e3m/test.jsonl")         # 400 条，单规则
    test_amb = load("e3a/test.jsonl")        # 300 条，歧义

    rng.shuffle(unamb); rng.shuffle(amb)
    train = unamb[:1600] + amb[:850]
    rng.shuffle(train)
    for r in train:
        if r.get("hidden"):  # 歧义样本：把 response 的规则行换成集合
            lines = r["response"].splitlines()
            lines[5] = SET_STR
            r["response"] = "\n".join(lines)
            r["target_set"] = [x.strip() for x in SET_STR.split("|")]
        else:
            r["target_set"] = [r["case"]["rule"]]
    # 测试：单规则 150 + 歧义 150
    test_u = test_un[:150]
    test_a = test_amb[:150]
    for r in test_a:
        r["target_set"] = [x.strip() for x in SET_STR.split("|")]
    for r in test_u:
        r["target_set"] = [r["case"]["rule"]]
    for name, data in (("train", train), ("test_unamb", test_u), ("test_amb", test_a)):
        p = Path("e3s"); p.mkdir(exist_ok=True)
        with (p / f"{name}.jsonl").open("w") as fh:
            for r in data: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(name, len(data))

if __name__ == "__main__":
    main()
