#!/usr/bin/env python3
"""E7 直接执行重打分：冻结台账的 sale 表达式在两个扰动下各算一次，不经过读者。"""
from __future__ import annotations
import argparse, json, re
from pathlib import Path

LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")

def parse(raw):
    prem, der = {}, {}
    for line in (raw or "").splitlines():
        line = line.replace("<END>", "").strip().strip("|").strip()
        m = LINE.match(line)
        if not m:
            continue
        name, rhs = m.groups()
        parts = rhs.split("=")
        if len(parts) == 1:
            try: prem[name] = float(parts[0])
            except ValueError: pass
        else:
            der[name] = parts[0].strip()
    return prem, der

def ev(expr, env):
    for k, v in env.items():
        expr = re.sub(rf"\b{re.escape(k)}\b", repr(float(v)), expr)
    return eval(expr, {"__builtins__": {}}, {})

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("data/e7/test.jsonl"))
    ap.add_argument("--pred", type=Path, default=Path("data/e7/pred.jsonl"))
    args = ap.parse_args()
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    stats = {"both": 0, "a_only": 0, "b_only": 0, "neither": 0, "missing": 0}
    pair_stats = {"both": 0, "a_only": 0, "b_only": 0, "neither": 0}
    halves = {"a": 0, "b": 0}
    for it, pr in zip(items, preds):
        c = it["case"]
        prem, der = parse(pr.get("raw", ""))
        expr = der.get("sale")
        ok_a = ok_b = False
        if expr:
            env = {k: prem.get(k, 0.0) for k in ("tag", "rate_a", "rate_b", "vat")}
            env.update({k: v for k, v in prem.items()})
            try:
                env_a = dict(env); env_a["rate_a"] = 90.0
                env_b = dict(env); env_b["rate_b"] = 90.0
                ok_a = abs(ev(expr, env_a) - c["exp_a"]) < 1e-6
                ok_b = abs(ev(expr, env_b) - c["exp_b"]) < 1e-6
            except Exception:
                pass
        else:
            stats["missing"] += 1
        key = "both" if ok_a and ok_b else "a_only" if ok_a else "b_only" if ok_b else "neither"
        stats[key] += 1
        halves["a"] += ok_a; halves["b"] += ok_b
        pair_stats.setdefault("has_" + key, 0)
        pair_stats[key] = pair_stats.get(key, 0) + 1
    n = len(items)
    print(f"items={n} halves: a={halves['a']}/{n} b={halves['b']}/{n}")
    print("item-level:", {k: stats[k] for k in ("both", "a_only", "b_only", "neither", "missing")})
    # pair-level：同一 pair 的两条 item 都要 both
    by_pair = {}
    for it, pr in zip(items, preds):
        c = it["case"]; prem, der = parse(pr.get("raw", "")); expr = der.get("sale")
        ok_a = ok_b = False
        if expr:
            env = dict(prem)
            try:
                env_a = dict(env); env_a["rate_a"] = 90.0
                env_b = dict(env); env_b["rate_b"] = 90.0
                ok_a = abs(ev(expr, env_a) - c["exp_a"]) < 1e-6
                ok_b = abs(ev(expr, env_b) - c["exp_b"]) < 1e-6
            except Exception:
                pass
        by_pair.setdefault(it["pair"], []).append(ok_a and ok_b)
    pairs_both = sum(all(v) for v in by_pair.values())
    print(f"pairs={len(by_pair)} pair_both={pairs_both} ({100*pairs_both/len(by_pair):.0f}%)")

if __name__ == "__main__":
    main()
