#!/usr/bin/env python3
"""E7 scorer 自查：oracle 对必须 4/4 通过，固定模板对必须 0 个 pair credit。
然后按 pair 分组重跑真实台账，报 both / a_only / b_only / neither。
"""
from __future__ import annotations
import argparse, json, re
from pathlib import Path

LINE = re.compile(r"^([^=]+?)=(.*)$")

def parse(raw):
    prem, der = {}, []
    for line in (raw or "").splitlines():
        line = line.replace("<END>", "").strip().strip("|").strip()
        m = LINE.match(line)
        if not m:
            continue
        name, rhs = m.groups()
        parts = rhs.split("=")
        if len(parts) == 1:
            try: prem[name.strip()] = float(parts[0])
            except ValueError: pass
        else:
            try: val = float(parts[-1])
            except ValueError: continue
            der.append((name.strip(), "=".join(parts[:-1]).strip(), val))
    return prem, der

def ev(expr, env):
    for k, v in sorted(env.items(), key=lambda kv: -len(kv[0])):
        expr = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(k)}(?![A-Za-z0-9_])", repr(float(v)), expr)
    return eval(expr, {"__builtins__": {}}, {})

def score_item(raw, case):
    prem, der = parse(raw)
    sale = [d for d in der if abs(d[2] - case["sale"]) < 1e-6]
    if not sale:
        return False, False
    expr = sale[0][1]
    ok_a = ok_b = False
    try:
        env_a = dict(prem); env_a["rate_a"] = 90.0
        env_b = dict(prem); env_b["rate_b"] = 90.0
        ok_a = abs(ev(expr, env_a) - case["exp_a"]) < 1e-6
        ok_b = abs(ev(expr, env_b) - case["exp_b"]) < 1e-6
    except Exception:
        pass
    return ok_a, ok_b

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("data/e7/test.jsonl"))
    ap.add_argument("--pred", type=Path, default=Path("data/e7/pred.jsonl"))
    args = ap.parse_args()
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]

    # --- 自查 ---
    a = items[0]; b = items[1]
    oracle_a = (f"tag={a['case']['tag']}\nrate_a=85\nrate_b=85\nvat={a['case']['tax']}\n"
                f"sale=tag*rate_a/100={a['case']['sale']}\n")
    oracle_b = (f"tag={b['case']['tag']}\nrate_a=85\nrate_b=85\nvat={b['case']['tax']}\n"
                f"sale=tag*rate_b/100={b['case']['sale']}\n")
    tmpl_a = tmpl_b = f"tag={a['case']['tag']}\nrate_a=85\nrate_b=85\nvat={a['case']['tax']}\nsale=tag*rate_a/100={a['case']['sale']}\n"
    o = [score_item(oracle_a, a["case"]), score_item(oracle_a, b["case"]),
         score_item(oracle_b, a["case"]), score_item(oracle_b, b["case"])]
    t = [score_item(tmpl_a, a["case"]), score_item(tmpl_a, b["case"]),
         score_item(tmpl_b, a["case"]), score_item(tmpl_b, b["case"])]
    print("oracle pair: A-item", o[0], "B-item", o[2], "| template A-item", t[0], "B-item", t[1])
    assert o[0] == (True, True) and o[3] == (True, True), "oracle ledgers must pass both probes on their own item"
    assert o[1] == (False, False) and o[2] == (False, False), "oracle ledgers must fail the other trace"
    assert t[0] == (True, True) and t[1] == (False, False), "template must pass A, fail B"
    print("scorer self-check: PASS (oracle 4/4, template A-yes/B-no)")

    # --- 真实台账按 pair 分组 ---
    counts = {"both": 0, "a_only": 0, "b_only": 0, "neither": 0}
    pairs = {}
    for it, pr in zip(items, preds):
        ok_a, ok_b = score_item(pr.get("raw", ""), it["case"])
        key = "both" if ok_a and ok_b else "a_only" if ok_a else "b_only" if ok_b else "neither"
        counts[key] += 1
        pairs.setdefault(it["pair"], []).append(ok_a and ok_b)
    pb = sum(all(v) for v in pairs.values())
    print(f"items=200 counts={counts}")
    print(f"pairs={len(pairs)} pair_both={pb} ({100*pb/len(pairs):.0f}%)")
    assert counts["both"] + counts["a_only"] + counts["b_only"] + counts["neither"] == len(items)
    assert pb * 2 <= counts["both"], "pair credit cannot exceed item credit"

if __name__ == "__main__":
    main()
