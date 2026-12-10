#!/usr/bin/env python3
"""E5 评测：陌生族上的台账合法性 / 覆盖率 / 一致性 / 规则 identity / 下游。"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent / "benchmark") if (ROOT.parent / "benchmark").exists() else str(ROOT))
from e2_rulecheck import eval_rule  # noqa: E402

NUM = re.compile(r"-?\d[\d,]*")
LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")

def parse(text):
    recs = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line == "<END>":
            continue
        m = LINE.match(line)
        if not m:
            continue
        name, rhs = m.groups()
        parts = rhs.split("=")
        if len(parts) == 1:
            try: recs[name] = ("", float(parts[0]))
            except ValueError: pass
        else:
            expr, val = "=".join(parts[:-1]).strip(), parts[-1].strip()
            try: recs[name] = (expr, float(val))
            except ValueError: pass
    return recs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--items", type=Path, required=True)
    args = ap.parse_args()
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    n = len(preds)
    legal = cover = consist = ident = 0
    for pr, it in zip(preds, items):
        text = pr.get("raw") or "\n".join(
            f"{f}={v}" for f, v in zip(pr.get("fields", []), pr.get("values", [])))
        recs = parse(text)
        prem = it["case"]["premise"]; rule = it["case"]["rule"]
        # 覆盖：前提 + 派生都在
        have_prem = all(k in recs for k in prem)
        have_der = all(k in recs for k in rule)
        cover += have_prem and have_der
        if not (have_prem and have_der):
            continue
        # 合法 + 一致：所有派生表达式能求值且等于声明值
        env, ok = {}, True
        for k, (expr, val) in recs.items():
            if k in prem:
                env[k] = float(prem[k]); continue
            try:
                got = eval_rule(expr, dict(env))
            except Exception:
                ok = False; break
            if abs(got - val) > 1e-6:
                ok = False; break
            env[k] = val
        legal += ok
        if not ok:
            continue
        # 规则 identity：在另一个前提下（折扣改 90）比较派生值与真规则
        alt = dict(prem); alt["discount"] = 90
        good = True
        for k, expr in rule.items():
            want_env = {kk: float(alt[kk]) for kk in alt}
            for prev in rule:
                if prev == k: break
                want_env[prev] = eval_rule(rule[prev], want_env)
            try:
                want = eval_rule(rule[k], want_env)
                got = eval_rule(recs[k][0], want_env)
            except Exception:
                good = False; break
            if abs(want - got) > 1e-6:
                good = False; break
        ident += good
        consist += 1
    print(f"n={n} coverage={100*cover/n:.0f} legal={100*legal/n:.0f} "
          f"consistent={100*consist/n:.0f} identity={100*ident/n:.0f}")

if __name__ == "__main__":
    main()
