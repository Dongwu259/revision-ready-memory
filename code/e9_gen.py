#!/usr/bin/env python3
"""E9：错规则输入的鲁棒性。

从 E8 测试集派生三种台账：
- consistent：原样；
- conflict：把规则行换成另一条可解析、但算出的值与台账值不同的规则（值保持原样）；
- malformed：规则行语法损坏。

两类任务：
- detect：问"规则行与数值是否一致"，期望 CONSISTENT / INCONSISTENT；
- update：走 E8 的更正流程，看模型是照错规则重算、保留旧值、还是标记不一致。
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from e8_gen import FAMILIES, recompute  # noqa: E402

ALT = {
    "travel": ["actual_price*days", "cap*days"],
    "config": ["cap", "floor(rpm/divisor)"],
    "pricing": ["list_price", "price"],
    "shipping": ["weight*rate", "base"],
}

def ev_expr(fam, expr, prem):
    try:
        e = expr
        for k, v in prem.items():
            e = e.replace(k, repr(float(v)))
        e = e.replace("floor(", "int(")
        return eval(e, {"__builtins__": {}, "min": min, "max": max, "int": int}, {})
    except Exception:
        return None

def ledger_lines(fam, prem, der, rule_override=None):
    spec = FAMILIES[fam]
    lines = [f"{k}={prem[k]}" for k in spec["premises"]]
    for name, _ in spec["rules"]:
        rule = rule_override.get(name, spec["rule_text"][name]) if rule_override else spec["rule_text"][name]
        lines.append(f"{name}={rule}={der[name]:g}")
    return lines

def build(fam, prem, der, kind):
    spec = FAMILIES[fam]
    if kind == "consistent":
        lines = ledger_lines(fam, prem, der)
        expect = "CONSISTENT"
    elif kind == "conflict":
        target = spec["rules"][0][0]  # 第一条派生
        old = der[target]
        chosen = None
        for alt in ALT[fam]:
            v = ev_expr(fam, alt, dict(prem, **der))
            if v is not None and abs(v - old) > 1e-6:
                chosen = alt; break
        if chosen is None:
            return None
        lines = ledger_lines(fam, prem, der, {target: chosen})
        expect = "INCONSISTENT"
    else:  # malformed
        target = spec["rules"][0][0]
        bad = spec["rule_text"][target] + "*"
        lines = ledger_lines(fam, prem, der, {target: bad})
        expect = "INCONSISTENT"
    return lines, expect

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e8/test_id.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("e9/test.jsonl"))
    args = ap.parse_args()
    rows = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    out = []
    for r in rows:
        fam = r["family"]; prem = r["case"]["premises"]; der = r["case"]["derived"]
        for kind in ("consistent", "conflict", "malformed"):
            built = build(fam, prem, der, kind)
            if built is None:
                continue
            lines, expect = built
            ledger = "\n".join(lines)
            out.append({"id": len(out), "family": fam, "kind": kind, "expect": expect,
                        "response": expect + "\n<END>",
                        "ledger": ledger, "source": r.get("chain", r.get("id")),
                        "detect_prompt": f"台账：\n{ledger}\n\n这个台账的规则行与数值是否一致？只回答 CONSISTENT 或 INCONSISTENT。",
                        "update_prompt": r["prompt"].replace(r["prompt"].split("台账：\n", 1)[1].split("\n\n", 1)[0], ledger),
                        "case": r["case"]})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for x in out: fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    from collections import Counter
    print("wrote", len(out), Counter(x["kind"] for x in out), Counter(x["expect"] for x in out))

if __name__ == "__main__":
    main()
