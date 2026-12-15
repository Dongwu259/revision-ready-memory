#!/usr/bin/env python3
"""E11：条件化策略——先校验，不一致就拒绝更新，一致才更新。

训练数据：
- 一致台账：prompt=E8 更新 prompt，response=更新后的台账；
- 冲突/损坏台账：同样的更正，但 response="INCONSISTENT<END>"（停止更新）。
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e8_gen import FAMILIES  # noqa: E402
from e9_gen import build  # noqa: E402

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e8/train.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("e11/train.jsonl"))
    args = ap.parse_args()
    rows = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    out = []
    for r in rows:
        fam = r["family"]; prem = r["case"]["premises"]; der = r["case"]["derived"]
        out.append({"prompt": r["prompt"], "response": r["response"], "split": "train", "kind": "consistent"})
        base_prompt = r["prompt"]
        ledger_old = base_prompt.split("台账：\n", 1)[1].split("\n\n", 1)[0]
        for kind in ("conflict", "malformed"):
            built = build(fam, prem, der, kind)
            if built is None:
                continue
            lines, _ = built
            prompt = base_prompt.replace(ledger_old, "\n".join(lines))
            out.append({"prompt": prompt, "response": "INCONSISTENT\n<END>", "split": "train", "kind": kind})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for x in out: fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    from collections import Counter
    print("rows", len(out), Counter(x["kind"] for x in out))

if __name__ == "__main__":
    main()
