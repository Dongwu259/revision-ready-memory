#!/usr/bin/env python3
"""E13：长程序列（20 步更正/族），用于测修订漂移与遗忘策略。"""
from __future__ import annotations
import argparse, json, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e8_gen import FAMILIES, gen_step  # noqa: E402

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", type=int, default=30)
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--seed", type=int, default=20261208)
    ap.add_argument("--out", type=Path, default=Path("e13/long.jsonl"))
    args = ap.parse_args()
    rng = random.Random(args.seed)
    fams = ["travel", "config", "pricing"]
    rows = []
    for c in range(args.chains):
        fam = fams[c % len(fams)]
        spec = FAMILIES[fam]
        prem = {k: fn(rng) for k, fn in spec["sample"].items()}
        for s in range(args.steps):
            ks = rng.sample(spec["premises"], rng.choice([1, 1, 2]))
            changes = {k: (prem[k], spec["sample"][k](rng)) for k in ks}
            item = gen_step(fam, prem, changes)
            if item is None:
                continue
            item["chain"] = f"{fam}-{c}"
            item["step"] = s
            rows.append(item)
            prem = item["case"]["new_premises"]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("rows", len(rows), "chains", len({r["chain"] for r in rows}),
          "steps", max(r["step"] for r in rows) + 1)

if __name__ == "__main__":
    main()
