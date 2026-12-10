#!/usr/bin/env python3
"""E14：多观测规则归纳。

每条 trace 给 k 次（前提，结果）观测，不写规则；枚举文法候选并保留与所有观测一致的。
测：需要几次观测才能唯一确定规则；不唯一时集合是否含真规则。
"""
from __future__ import annotations
import argparse, json, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e3d_grammar import cands, ev  # noqa: E402

RULES = ["min(actual_price,cap)*days", "cap*days", "actual_price*days",
         "max(actual_price,cap)*days"]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--obs", type=int, default=5)
    ap.add_argument("--balanced", action="store_true")
    ap.add_argument("--seed", type=int, default=20261209)
    ap.add_argument("--out", type=Path, default=Path("e14/items.jsonl"))
    args = ap.parse_args()
    rng = random.Random(args.seed)
    rows = []
    for i in range(args.n):
        rule = RULES[i % len(RULES)]
        obs = []
        for j in range(args.obs):
            if args.balanced:
                c = rng.choice([400, 450, 500, 550])
                a = (c - rng.choice([20, 40, 60])) if j % 2 == 0 else (c + rng.choice([20, 40, 60]))
                a = max(100, a)
            else:
                a = rng.choice([420, 480, 520, 560, 620]); c = rng.choice([400, 450, 500, 550])
            d = rng.randint(3, 9)
            try:
                v = ev(rule, a, c, d)
            except Exception:
                v = None
            if v is None: break
            obs.append({"actual_price": a, "cap": c, "days": d, "value": v})
        if len(obs) == args.obs:
            rows.append({"id": i, "rule": rule, "obs": obs})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("items", len(rows))

if __name__ == "__main__":
    main()
