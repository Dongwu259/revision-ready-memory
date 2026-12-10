#!/usr/bin/env python3
"""E3s 评测：规则集合的质量 + 弃权/作答策略的覆盖率与精度。"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmark"))
from e2_rulecheck import eval_rule  # noqa: E402
from e3_audit import sig  # noqa: E402

PROBE = {"actual_price": 100.0, "cap": 300.0, "days": 1.0}

def f(x):
    try: return float(str(x).strip())
    except ValueError: return None

def corrected_env(case):
    env = {"actual_price": float(case["actual"]), "cap": float(case["cap"]), "days": float(case["days"])}
    if "days_new" in case:
        env["days"] = float(case["days_new"])
    if "cap_new" in case:
        env["cap"] = float(case["cap_new"])
    return env

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--items", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    n = len(preds)
    sizes = {"1": 0, "2": 0, "bad": 0}
    target_in_set = exact_set = single_ok = 0
    answered = correct = abstained = 0
    for pr, it in zip(preds, items):
        raw = (pr.get("values") or [""] * 9)[5] or ""
        members = [m.strip() for m in raw.split("|") if m.strip()]
        targets = it.get("target_set") or [it["case"]["rule"]]
        ts = {sig(t) for t in targets if sig(t)}
        ms = {sig(m) for m in members if sig(m)}
        sizes[str(len(members)) if len(members) in (1, 2) else "bad"] += 1
        # 集合是否覆盖目标语义
        target_in_set += bool(ts & ms)
        exact_set += (ms == ts)
        if len(members) == 1:
            single_ok += bool(ms and ms == ts)
        # 下游策略：集合内规则在更正后是否一致
        env = corrected_env(it["case"])
        vals = []
        for m in members:
            try:
                vals.append(round(eval_rule(m, dict(env)), 6))
            except Exception:
                vals.append(None)
        vals = [v for v in vals if v is not None]
        if not vals:
            continue
        if len(set(vals)) == 1:
            answered += 1
            correct += abs(vals[0] - it["case"]["lodging_after"]) < 1e-6
        else:
            abstained += 1
    print(f"n={n} size1={sizes['1']} size2={sizes['2']} bad={sizes['bad']}")
    print(f"target_in_set={100*target_in_set/n:.0f} exact_set={100*exact_set/n:.0f} "
          f"single_ok={100*single_ok/n:.0f}")
    if answered:
        print(f"answered={answered} ({100*answered/n:.0f}%) precision={100*correct/answered:.0f}% "
              f"abstained={abstained}")

if __name__ == "__main__":
    main()
