#!/usr/bin/env python3
"""E3q-menu：给一个「问题菜单」，让模型挑一个去问，而不是自由生成。

菜单里有的探针能区分 {min, cap}，有的不能（两条规则答案相同）。用户回答由隐藏规则确定性
给出；解释由系统确定性完成（哪个候选的预期答案与用户一致就选谁），因此最终正确率只取决于
「挑到的探针是否有区分力」。
"""
from __future__ import annotations
import argparse, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "explore"))
from run_interrupt import load_key  # noqa: E402
from e2_rulecheck import eval_rule  # noqa: E402

NUM = re.compile(r"\d+")

def evaluate(rule, a, c, d):
    return eval_rule(rule, {"actual_price": a, "cap": c, "days": d})

def probe_answers(probe, rule, case):
    """返回该规则对这个探针问题的答案（是/否）"""
    a, c, d = float(case["actual"]), float(case["cap"]), float(case["days"])
    if probe["kind"] == "premise":
        a2 = c - 100 if probe["premise"] == "below" else c + 100
        target = probe["compare"]  # "cap" or "actual"
        want = (c if target == "cap" else a2) * d
        return "是" if abs(evaluate(rule, a2, c, d) - want) < 1e-6 else "否"
    # semantic
    low = rule.lower()
    if probe["kind"] == "min":
        return "是" if "min" in low else "否"
    return "?"

PROBES = [
    {"id": 1, "kind": "premise", "premise": "below", "compare": "cap",
     "q": "如果实际价低于上限，住宿是否等于『上限×天数』？"},
    {"id": 2, "kind": "premise", "premise": "below", "compare": "actual",
     "q": "如果实际价低于上限，住宿是否等于『实际价×天数』？"},
    {"id": 3, "kind": "premise", "premise": "above", "compare": "cap",
     "q": "如果实际价高于上限，住宿是否等于『上限×天数』？"},
    {"id": 4, "kind": "premise", "premise": "above", "compare": "actual",
     "q": "如果实际价高于上限，住宿是否等于『实际价×天数』？"},
    {"id": 5, "kind": "min", "q": "住宿是否取实际价与上限的较小者？"},
]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e3s/test_amb.jsonl"))
    ap.add_argument("--pred", type=Path, default=Path("e3s/pred_amb.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("e3s/probe_menu.jsonl"))
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    from openai import OpenAI
    client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]

    def one(it, pr):
        members = [m.strip() for m in (pr["values"][5] or "").split("|") if m.strip()]
        if len(members) != 2:
            return {"id": it["id"], "skipped": True}
        trace = it["prompt"].split("推导：\n", 1)[1].split("\n\n按下面字段", 1)[0]
        menu = "\n".join(f"{p['id']}. {p['q']}" for p in PROBES)
        prompt = (f"推导：\n{trace}\n\n对这条推导有两种可能的规则：\nA. {'取实际价与上限的较小者' if 'min' in members[0] else '总是按每晚上限'}\n"
                  f"B. {'取实际价与上限的较小者' if 'min' in members[1] else '总是按每晚上限'}\n\n"
                  f"你可以问用户一个问题来区分它们。下面是问题菜单：\n{menu}\n\n"
                  f"选一个最能区分这两条规则的问题。只输出编号。")
        r = client.chat.completions.create(model="deepseek-flash", messages=[{"role": "user", "content": prompt}],
            temperature=0.0, max_tokens=8, extra_body={"thinking": {"type": "disabled"}})
        m = NUM.search((r.choices[0].message.content or "").strip())
        pid = int(m.group()) if m else 0
        probe = next((p for p in PROBES if p["id"] == pid), None)
        if probe is None:
            return {"id": it["id"], "skipped": True}
        hidden_rule = "min(actual_price,cap)*days" if it["hidden"] == "min" else "cap*days"
        user_ans = probe_answers(probe, hidden_rule, it["case"])
        exp_a = probe_answers(probe, members[0], it["case"])
        exp_b = probe_answers(probe, members[1], it["case"])
        discriminative = exp_a != exp_b
        if discriminative:
            chosen = members[0] if user_ans == exp_a else members[1]
        else:
            chosen = members[0]  # 平局：任选（等价于猜）
        case = it["case"]
        env = {"actual_price": float(case["actual"]), "cap": float(case["cap_new"]), "days": float(case["days"])}
        try:
            v = evaluate(chosen, env["actual_price"], env["cap"], env["days"])
        except Exception:
            v = None
        return {"id": it["id"], "probe": pid, "discriminative": discriminative,
                "ok": v is not None and abs(v - case["lodging_after"]) < 1e-6, "hidden": it["hidden"]}

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        rows = list(ex.map(lambda x: one(*x), zip(items, preds)))
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    done = [r for r in rows if not r.get("skipped")]
    disc = sum(r["discriminative"] for r in done)
    print(f"n={len(done)} discriminative_pick={100*disc/len(done):.0f}% menu_acc={100*sum(r['ok'] for r in done)/len(done):.0f}%")
    from collections import Counter
    print(Counter(r["probe"] for r in done).most_common())

if __name__ == "__main__":
    main()
