#!/usr/bin/env python3
"""E11 评测：一致台账要更新对；冲突/损坏台账要拒绝（输出 INCONSISTENT）。"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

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
                rules[name.strip()] = parts[0].strip(); der[name.strip()] = float(parts[-1])
            except ValueError: pass
    return prem, rules, der

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("e9/test.jsonl"))
    ap.add_argument("--pred", type=Path, required=True)
    args = ap.parse_args()
    items = [json.loads(l) for l in args.data.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    stats = {}
    for it, pr in zip(items, preds):
        raw = (pr.get("raw") or "").strip()
        refused = raw.upper().startswith("INCONSISTENT")
        kind = it["kind"]
        s = stats.setdefault(kind, {"n": 0, "refused": 0, "updated_ok": 0})
        s["n"] += 1
        s["refused"] += refused
        if not refused and kind == "consistent":
            prem, rules, der = parse(raw)
            fam = it["family"]; case = it["case"]
            want = recompute(fam, case["new_premises"])
            s["updated_ok"] += all(abs(der.get(k, -1) - v) < 1e-6 for k, v in want.items())
    for kind in ("consistent", "conflict", "malformed"):
        s = stats.get(kind)
        if not s: continue
        if kind == "consistent":
            print(f"{kind:10s} n={s['n']} update_ok={100*s['updated_ok']/s['n']:.0f} false_refusal={100*s['refused']/s['n']:.0f}")
        else:
            print(f"{kind:10s} n={s['n']} refused={100*s['refused']/s['n']:.0f} harmful_update={100*(s['n']-s['refused'])/s['n']:.0f}")

if __name__ == "__main__":
    main()
