#!/usr/bin/env python3
"""隐藏探针审计：规则串是否真的等同于 gold 规则（而不只是答对了这一次）。

两个探针（days=1）：
  P1: actual=100, cap=300  (actual<cap)
  P2: actual=300, cap=100  (actual>cap)
各规则的签名：(min, cap, actual, max) = (100,100), (300,100), (100,300), (300,300)
两条探针都对上，才算规则一致。
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmark"))
from e2_rulecheck import eval_rule  # noqa: E402

PROBES = [{"actual_price": 100.0, "cap": 300.0, "days": 1.0},
          {"actual_price": 300.0, "cap": 100.0, "days": 1.0}]

def sig(rule: str):
    try:
        return tuple(round(eval_rule(rule, dict(p)), 6) for p in PROBES)
    except Exception:
        return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--items", type=Path, required=True)
    ap.add_argument("--rule-source", choices=["values5", "picked"], default="values5")
    args = ap.parse_args()
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    stats = {}
    for pr, it in zip(preds, items):
        rule = pr.get("picked") if args.rule_source == "picked" else (pr.get("values") or [None]*9)[5]
        gold = it["case"]["rule"]
        gs = sig(gold); s = sig(rule or "")
        k = it["rule"]
        st = stats.setdefault(k, {"n": 0, "token": 0, "identity": 0})
        st["n"] += 1
        st["token"] += s is not None
        st["identity"] += (s is not None and s == gs)
    tot = {"n": 0, "token": 0, "identity": 0}
    for k, st in sorted(stats.items()):
        for key in tot: tot[key] += st[key]
        print(f"{k:6s} n={st['n']:3d} parseable={100*st['token']/st['n']:3.0f} "
              f"identity={100*st['identity']/st['n']:3.0f}")
    print(f"ALL    n={tot['n']:3d} parseable={100*tot['token']/tot['n']:.0f} "
          f"identity={100*tot['identity']/tot['n']:.0f}")

if __name__ == "__main__":
    main()
