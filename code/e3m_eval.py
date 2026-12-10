#!/usr/bin/env python3
"""E3m 评测：写者直接输出的规则是否合法、一致、可迁移（不做枚举/选择）。"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmark"))
from e2_rulecheck import eval_rule  # noqa: E402

FIELDS = ["actual_price", "cap", "days", "other", "budget",
          "lodging_rule", "lodging", "total_rule", "total"]

def f(x):
    try: return float(str(x).strip())
    except ValueError: return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--items", type=Path, required=True)
    args = ap.parse_args()
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    stats = {}
    for pr, it in zip(preds, items):
        v = (pr["values"] + [""] * 9)[:9]
        a, c, d = f(v[0]), f(v[1]), f(v[2]); lod = f(v[6])
        s = stats.setdefault(it["rule"], {"n": 0, "legal": 0, "consistent": 0, "transfer": 0, "values": 0})
        s["n"] += 1
        if lod is not None and lod == f(it["case"]["lodging"]):
            s["values"] += 1
        if None in (a, c, d, lod):
            continue
        env = {"actual_price": a, "cap": c, "days": d}
        try:
            val = eval_rule(v[5], dict(env))
            s["legal"] += 1
            if abs(val - lod) < 1e-6:
                s["consistent"] += 1
            env2 = dict(env, days=it["case"]["days_new"])
            after = eval_rule(v[5], env2)
            if abs(after - it["case"]["lodging_after"]) < 1e-6:
                s["transfer"] += 1
        except Exception:
            pass
    for rule, s in sorted(stats.items()):
        n = s["n"]
        print(f"{rule:6s} n={n:3d} values={100*s['values']/n:3.0f} legal={100*s['legal']/n:3.0f} "
              f"consistent={100*s['consistent']/n:3.0f} transfer={100*s['transfer']/n:3.0f}")

if __name__ == "__main__":
    main()
