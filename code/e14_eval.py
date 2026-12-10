#!/usr/bin/env python3
"""E14 评测：k 次观测下的一致性过滤。"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e3d_grammar import cands, ev  # noqa: E402

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e14/items.jsonl"))
    ap.add_argument("--maxk", type=int, default=5)
    args = ap.parse_args()
    rows = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    for k in range(1, args.maxk + 1):
        sizes, uniq, in_set = [], 0, 0
        for r in rows:
            obs = r["obs"][:k]
            # 候选名来自第一条观测的前提
            first = obs[0]
            cs = cands(first["actual_price"], first["cap"], first["days"])
            keep = []
            for name, _ in cs:
                if all(abs(ev(name, o["actual_price"], o["cap"], o["days"]) - o["value"]) < 1e-6
                       for o in obs):
                    keep.append(name)
            sizes.append(len(keep))
            uniq += len(keep) == 1
            in_set += r["rule"] in keep
        n = len(rows)
        print(f"k={k} mean_set={sum(sizes)/n:.1f} unique={100*uniq/n:.0f}% "
              f"true_in_set={100*in_set/n:.0f}% max_set={max(sizes)}")

if __name__ == "__main__":
    main()
