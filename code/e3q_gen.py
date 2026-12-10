#!/usr/bin/env python3
"""E3q-gen：让模型自己生成追问，而不是用固定模板；测问题是否足以消歧。"""
from __future__ import annotations
import argparse, json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "explore"))
from run_interrupt import load_key  # noqa: E402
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
    ap.add_argument("--out", type=Path, default=Path("e3s/probe_gen.jsonl"))
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    from openai import OpenAI
    client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")

    def chat(prompt, max_tokens=60):
        r = client.chat.completions.create(model="deepseek-flash", messages=[{"role": "user", "content": prompt}],
            temperature=0.0, max_tokens=max_tokens, extra_body={"thinking": {"type": "disabled"}})
        return (r.choices[0].message.content or "").strip()

    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]

    def one(it, pr):
        members = [m.strip() for m in (pr["values"][5] or "").split("|") if m.strip()]
        if len(members) != 2:
            return {"id": it["id"], "skipped": True}
        trace = it["prompt"].split("推导：\n", 1)[1].split("\n\n按下面字段", 1)[0]
        q = chat(f"两条候选规则：\nA. {describe(members[0])}\nB. {describe(members[1])}\n\n"
                 f"推导：\n{trace}\n\n问用户一个只有是/否答案的问题来区分这两条规则。只输出问题本身。")
        hidden = it["hidden"]
        ans = chat(f"你是报销经办人。用户问：{q}\n你实际执行的规则是：{describe(members[0] if hidden=='min' else members[1])}。"
                   f"只回答「是」或「否」，不要解释。")
        choice = chat(f"候选规则：\nA. {describe(members[0])}  [{members[0]}]\nB. {describe(members[1])}  [{members[1]}]\n\n"
                      f"系统问用户：{q}\n用户回答：{ans}\n\n用户的回答对应哪条规则？只输出 A 或 B。", 8)
        idx = 0 if choice.upper().startswith("A") else 1 if choice.upper().startswith("B") else -1
        rule = members[idx] if idx >= 0 else None
        case = it["case"]
        env = {"actual_price": float(case["actual"]), "cap": float(case["cap_new"]), "days": float(case["days"])}
        try:
            v = eval_rule(rule, env) if rule else None
        except Exception:
            v = None
        return {"id": it["id"], "q": q, "ans": ans, "choice": choice, "rule": rule, "hidden": hidden,
                "ok": v is not None and abs(v - case["lodging_after"]) < 1e-6}

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        rows = list(ex.map(lambda x: one(*x), zip(items, preds)))
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    done = [r for r in rows if not r.get("skipped")]
    print(f"n={len(done)} genq_acc={100*sum(r['ok'] for r in done)/len(done):.0f}")
    for r in done[:3]:
        print('Q:', r['q'][:70], '| A:', r['ans'][:6], '| pick', r['choice'][:2])

if __name__ == "__main__":
    main()
