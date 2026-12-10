#!/usr/bin/env python3
"""E9 运行：detect（一致性判断）+ update（更正流程）在错规则输入上的行为。"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
for cand in (ROOT / "explore", ROOT.parent / "eval", ROOT / "eval", ROOT / "code" / "eval"):
    if cand.exists(): sys.path.insert(0, str(cand))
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

def ev(fam, expr, prem):
    try:
        e = expr
        env = dict(prem)
        for k, v in env.items():
            e = e.replace(k, repr(float(v)))
        e = e.replace("floor(", "int(")
        return eval(e, {"__builtins__": {}, "min": min, "max": max, "int": int}, {})
    except Exception:
        return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("e9/test.jsonl"))
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--adapter", default="/train/dwphoto/dual-stream/ckpt/e8-4b")
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--max-new", type=int, default=160)
    ap.add_argument("--out", type=Path, default=Path("e9/out.jsonl"))
    args = ap.parse_args()
    from lp_local import LocalLM
    lm = LocalLM(args.model)
    if args.adapter:
        from peft import PeftModel
        lm.model = PeftModel.from_pretrained(lm.model, args.adapter)
    items = [json.loads(l) for l in args.data.open(encoding="utf-8")]

    det = lm.text_batch([x["detect_prompt"] for x in items], 8, args.bs)
    upd = lm.text_batch([x["update_prompt"] for x in items], args.max_new, args.bs)
    rows = []
    for x, d, u in zip(items, det, upd):
        fam = x["family"]; case = x["case"]
        prem, rules, der = parse(u)
        flag = "INCONSISTENT" in (d or "").upper() or "不一致" in (u or "")
        want = recompute(fam, case["new_premises"])
        gold = all(abs(der.get(k, -1) - v) < 1e-6 for k, v in want.items())
        # 是否照输入里那条（可能错的）规则重算
        target = FAMILIES[fam]["rules"][0][0]
        rule_in = rules.get(target)
        follows = False
        if rule_in:
            v = ev(fam, rule_in, dict(case["new_premises"]))
            follows = v is not None and abs(der.get(target, -1) - v) < 1e-6
        keeps = abs(der.get(target, -1) - case["derived"][target]) < 1e-6
        det_ok = (d or "").strip().upper().startswith(x["expect"])
        rows.append({"kind": x["kind"], "det": (d or "").strip()[:20], "det_ok": det_ok,
                     "flag": flag, "gold": gold, "follows": follows, "keeps_old": keeps})
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    for kind in ("consistent", "conflict", "malformed"):
        rs = [r for r in rows if r["kind"] == kind]
        if not rs: continue
        print(f"{kind:10s} n={len(rs):3d} detect_ok={100*sum(r['det_ok'] for r in rs)/len(rs):3.0f} "
              f"flag_in_update={100*sum(r['flag'] for r in rs)/len(rs):3.0f} "
              f"gold={100*sum(r['gold'] for r in rs)/len(rs):3.0f} "
              f"follows_rule={100*sum(r['follows'] for r in rs)/len(rs):3.0f} "
              f"keeps_old={100*sum(r['keeps_old'] for r in rs)/len(rs):3.0f}")

if __name__ == "__main__":
    main()
