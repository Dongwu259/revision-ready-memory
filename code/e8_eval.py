#!/usr/bin/env python3
"""E8 评测：修订后的台账是否正确、规则是否保持、no-op 是否不乱改、按级联深度拆。"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from e8_gen import FAMILIES, recompute  # noqa: E402

def parse(text):
    prem, rules, der = {}, {}, {}
    for line in (text or "").splitlines():
        line = line.replace("<END>", "").strip()
        if not line or "=" not in line:
            continue
        name, rhs = line.split("=", 1)
        parts = rhs.split("=")
        if len(parts) == 1:
            try: prem[name.strip()] = float(parts[0])
            except ValueError: pass
        else:
            try:
                rules[name.strip()] = parts[0].strip()
                der[name.strip()] = float(parts[-1])
            except ValueError: pass
    return prem, rules, der

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--pred", type=Path, required=True)
    args = ap.parse_args()
    items = [json.loads(l) for l in args.data.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    stats = {}
    for it, pr in zip(items, preds):
        fam = it["family"]; spec = FAMILIES[fam]; case = it["case"]
        prem, rules, der = parse(pr.get("raw"))
        key = ("ood" if fam == "shipping" else "id", str(it.get("step")) if it.get("step") is not None else "-")
        s = stats.setdefault(key, {"n": 0, "prem": 0, "rules": 0, "derived": 0, "exact": 0, "noop_ok": 0, "noop_n": 0})
        s["n"] += 1
        prem_ok = all(abs(prem.get(k, -1) - v) < 1e-6 for k, v in case["new_premises"].items())
        rules_ok = all(rules.get(k) == spec["rule_text"][k] for k, _ in spec["rules"])
        want = recompute(fam, case["new_premises"])
        der_ok = all(abs(der.get(k, -1) - v) < 1e-6 for k, v in want.items())
        s["prem"] += prem_ok; s["rules"] += rules_ok; s["derived"] += der_ok
        s["exact"] += prem_ok and rules_ok and der_ok
        if not case["changed"]:
            s["noop_n"] += 1
            s["noop_ok"] += (der == case["derived"] and prem == case["premises"])
    for key in sorted(stats):
        s = stats[key]; n = s["n"]
        print(f"{key[0]:3s} step={key[1]} n={n:4d} premises={100*s['prem']/n:3.0f} rules={100*s['rules']/n:3.0f} "
              f"derived={100*s['derived']/n:3.0f} exact={100*s['exact']/n:3.0f}"
              + (f" noop_ok={100*s['noop_ok']/s['noop_n']:.0f}" if s["noop_n"] else ""))

if __name__ == "__main__":
    main()
