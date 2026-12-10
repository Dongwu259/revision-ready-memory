#!/usr/bin/env python3
"""E8 数据自检：目标台账能否从前提重算、规则行是否保持、级联是否接上。"""
from __future__ import annotations
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e8_gen import FAMILIES, recompute  # noqa: E402

def parse_ledger(text: str):
    prem, rules, der = {}, {}, {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line == "<END>":
            continue
        name, rhs = line.split("=", 1)
        parts = rhs.split("=")
        if len(parts) == 1:
            prem[name] = float(parts[0])
        else:
            rules[name] = parts[0].strip()
            der[name] = float(parts[-1])
    return prem, rules, der

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=Path("data/e8"))
    args = ap.parse_args()
    problems = []
    stats = {"rows": 0, "changed": 0, "noop": 0, "chains": 0}
    for split in ("train", "dev", "test_id", "test_ood", "test_chain", "test_hard"):
        rows = [json.loads(l) for l in (args.dir / f"{split}.jsonl").open(encoding="utf-8")]
        stats["rows"] += len(rows)
        stats["noop"] += sum(1 for r in rows if not r["case"]["changed"])
        stats["changed"] += sum(1 for r in rows if r["case"]["changed"])
        stats["chains"] += sum(1 for r in rows if "chain" in r)
        for r in rows:
            fam = r["family"]; spec = FAMILIES[fam]
            prem, rules, der = parse_ledger(r["response"])
            # 规则行必须保留
            for name, _ in spec["rules"]:
                if rules.get(name) != spec["rule_text"][name]:
                    problems.append((split, r.get("chain"), "rule", name, rules.get(name)))
            # 前提必须等于 new_premises
            for k, v in r["case"]["new_premises"].items():
                if abs(prem.get(k, -1) - v) > 1e-6:
                    problems.append((split, r.get("chain"), "premise", k, prem.get(k), v))
            # 派生值必须能从前提重算
            want = recompute(fam, r["case"]["new_premises"])
            for k, v in want.items():
                if abs(der.get(k, -1) - v) > 1e-6:
                    problems.append((split, r.get("chain"), "derived", k, der.get(k), v))
    # 级联：同 chain 相邻 step 的前提要接上
    rows = [json.loads(l) for l in (args.dir / "train.jsonl").open(encoding="utf-8")]
    chains = {}
    for r in rows:
        if "chain" in r:
            chains.setdefault(r["chain"], []).append(r)
    for cid, steps in chains.items():
        steps.sort(key=lambda r: r["step"])
        for a, b in zip(steps, steps[1:]):
            if a["case"]["new_premises"] != b["case"]["premises"]:
                problems.append(("chain", cid, "discontinuity", a["step"]))
    print(stats)
    print("problems", len(problems))
    for p in problems[:5]:
        print(p)

if __name__ == "__main__":
    main()
