#!/usr/bin/env python3
"""E3q：歧义时追问一句，再解释回答来定规则。

流程（全是 API，无需 GPU）：
1. 写者给出的规则集合（e3s/pred_amb.jsonl）里有两条候选；
2. 系统问一个固定的反事实问题：「如果实际房价低于上限，住宿按上限还是按实际价报销？」
3. 用户（flash，知道隐藏真规则）用自然语言回答；
4. 解释器（flash）根据问题、回答和两条候选，选出规则；
5. 用选中的规则在更正后复算，与真答案比较。

对照：猜（e3s 之前 4B 36%）、弃权（覆盖率 0）。
"""
from __future__ import annotations
import argparse, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "explore"))
from run_interrupt import load_key  # noqa: E402
from e2_rulecheck import eval_rule  # noqa: E402

PROBE = "如果实际房价低于每晚上限，住宿是按上限报销，还是按实际价报销？"
NUM = re.compile(r"-?\d[\d,]*")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e3s/test_amb.jsonl"))
    ap.add_argument("--pred", type=Path, default=Path("e3s/pred_amb.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("e3s/probe.jsonl"))
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    from openai import OpenAI
    client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")

    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]

    def ask_user(hidden):
        # 用户知道真规则，用自然语言回答（不暴露规则串）
        prompt = (f"你是报销经办人。回答这个问题，只说一句自然语言，不要解释：{PROBE}\n"
                  f"（你实际执行的规则是：{'取实际价与上限的较小者' if hidden=='min' else '总是按每晚上限'}。）")
        r = client.chat.completions.create(model="deepseek-flash", messages=[{"role":"user","content":prompt}],
            temperature=0.0, max_tokens=40, extra_body={"thinking":{"type":"disabled"}})
        return (r.choices[0].message.content or "").strip()

    def describe(rule):
        return ("取实际价与每晚上限的较小者" if "min" in rule.lower()
                else "总是按每晚上限" if rule.strip() == "cap*days" else rule)

    def interpret(q, answer, members):
        prompt = ("有两个候选规则：\nA. " + describe(members[0]) + "  [" + members[0] + "]\nB. " +
                  describe(members[1]) + "  [" + members[1] + "]" +
                  f"\n\n系统问用户：{q}\n用户回答：{answer}\n\n"
                  "用户的回答对应哪条规则？只输出 A 或 B。")
        r = client.chat.completions.create(model="deepseek-flash", messages=[{"role":"user","content":prompt}],
            temperature=0.0, max_tokens=8, extra_body={"thinking":{"type":"disabled"}})
        return (r.choices[0].message.content or "").strip()

    def one(it, pr):
        members = [m.strip() for m in (pr["values"][5] or "").split("|") if m.strip()]
        if len(members) != 2:
            return {"id": it["id"], "skipped": True}
        hidden = it["hidden"]
        ans = ask_user(hidden)
        choice = interpret(PROBE, ans, members)
        idx = 0 if choice.upper().startswith("A") else 1 if choice.upper().startswith("B") else -1
        rule = members[idx] if idx >= 0 else None
        case = it["case"]
        env = {"actual_price": float(case["actual"]), "cap": float(case["cap_new"]), "days": float(case["days"])}
        try:
            value = eval_rule(rule, env) if rule else None
        except Exception:
            value = None
        return {"id": it["id"], "answer": ans, "choice": choice, "rule": rule,
                "ok": value is not None and abs(value - case["lodging_after"]) < 1e-6,
                "hidden": hidden}

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        rows = list(ex.map(lambda x: one(*x), zip(items, preds)))
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    done = [r for r in rows if not r.get("skipped")]
    print(f"n={len(done)} probe_acc={100*sum(r['ok'] for r in done)/len(done):.0f} "
          f"(1 question per item)")

if __name__ == "__main__":
    main()
