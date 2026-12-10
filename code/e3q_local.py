#!/usr/bin/env python3
"""E3q-local：把追问的解释器换成同一个 4B（用户回答沿用已存的 flash 答案）。"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore", ROOT.parent / "eval", ROOT / "eval", ROOT / "code" / "eval"):
    if cand.exists():
        sys.path.insert(0, str(cand))
from e2_rulecheck import eval_rule  # noqa: E402

def describe(rule):
    low = rule.lower()
    if "min" in low: return "取实际价与每晚上限的较小者"
    if rule.strip() == "cap*days": return "总是按每晚上限"
    return rule

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e3s/test_amb.jsonl"))
    ap.add_argument("--pred", type=Path, default=Path("e3s/pred_amb.jsonl"))
    ap.add_argument("--probe", type=Path, default=Path("e3s/probe.jsonl"))
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--bs", type=int, default=16)
    args = ap.parse_args()
    from lp_local import LocalLM
    lm = LocalLM(args.model)
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    probes = {r["id"]: r for r in (json.loads(l) for l in args.probe.open(encoding="utf-8"))}
    prompts, meta = [], []
    for it, pr in zip(items, preds):
        members = [m.strip() for m in (pr["values"][5] or "").split("|") if m.strip()]
        ans = probes.get(it["id"], {}).get("answer", "")
        if len(members) != 2 or not ans:
            continue
        q = "如果实际房价低于每晚上限，住宿是按上限报销，还是按实际价报销？"
        prompts.append("有两个候选规则：\nA. " + describe(members[0]) + "  [" + members[0] + "]\nB. " +
                       describe(members[1]) + "  [" + members[1] + "]\n\n系统问用户：" + q +
                       "\n用户回答：" + ans + "\n\n用户的回答对应哪条规则？只输出 A 或 B。")
        meta.append((it, members))
    outs = lm.text_batch(prompts, 8, args.bs)
    ok = 0
    for (it, members), out in zip(meta, outs):
        idx = 0 if out.strip().upper().startswith("A") else 1 if out.strip().upper().startswith("B") else -1
        rule = members[idx] if idx >= 0 else None
        case = it["case"]
        env = {"actual_price": float(case["actual"]), "cap": float(case["cap_new"]), "days": float(case["days"])}
        try:
            v = eval_rule(rule, env) if rule else None
        except Exception:
            v = None
        ok += v is not None and abs(v - case["lodging_after"]) < 1e-6
    print(f"n={len(meta)} probe_acc_local={100*ok/len(meta):.0f}")

if __name__ == "__main__":
    main()
