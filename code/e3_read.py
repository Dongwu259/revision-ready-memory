#!/usr/bin/env python3
"""E3 读者侧：learned / oracle / free-text 三种笔记，改上限后问住宿。

learned 笔记只用写者输出的记录（含它写的规则），不含 gold 规则 id。
"""
from __future__ import annotations
import argparse, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore", ROOT / "code" / "eval", ROOT / "eval"):
    if cand.exists(): sys.path.insert(0, str(cand))

SYS = "你是一个严谨的助手。严格按照要求回答，不要展开，不要解释。"
NUM = re.compile(r"-?\d[\d,]*")
FIELDS = ["actual_price", "cap", "days", "other", "budget",
          "lodging_rule", "lodging", "total_rule", "total"]

def f(x):
    try: return float(str(x).strip())
    except ValueError: return None

def render_rule(rule, a, cap, d, unit="元/晚"):
    low = rule.lower()
    if "min" in low:
        return f"min(实际价 {a:g}, 上限 {cap:g}) × {d:g} 天"
    if "max" in low:
        return f"max(实际价 {a:g}, 上限 {cap:g}) × {d:g} 天（取较大者）"
    if "cap" in low and "actual" not in low:
        return f"上限 {cap:g} × {d:g} 天（按上限计，不取较小值）"
    if "actual" in low and "days" in low:
        return f"实际价 {a:g} × {d:g} 天（据实、不设上限）"
    # 通用替换：把字段名换成数值，保留算式结构
    r = rule.replace("actual_price", f"{a:g}").replace("cap", f"{cap:g}").replace("days", f"{d:g}")
    return r.replace("*", " × ")


def note_from_record(vals):
    a, cap, d = f(vals[0]), f(vals[1]), f(vals[2])
    o, lod, tot = f(vals[3]), f(vals[6]), f(vals[8])
    rule = vals[5].strip() or "?"
    if None in (a, cap, d, o, lod, tot):
        return None
    return (f"住宿 = {render_rule(rule, a, cap, d)} = {lod:g}\n"
            f"其他可报销 = {o:g}（不受本次更正影响）\n"
            f"合计 = {lod:g} + {o:g} = {tot:g}")


def note_oracle(case):
    rule = {"min": "min(actual_price,cap)*days", "cap": "cap*days",
            "actual": "actual_price*days"}[case["rule"]]
    return (f"住宿 = {render_rule(rule, case['actual'], case['cap'], case['days'])} = {case['lodging']:g}\n"
            f"其他可报销 = {case['other']:g}（不受本次更正影响）\n"
            f"合计 = {case['lodging']:g} + {case['other']:g} = {case['total']:g}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e3/test.jsonl"))
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--summary", type=Path, default=Path("e3/summaries.jsonl"))
    ap.add_argument("--memory", choices=["learned", "oracle", "free"], required=True)
    ap.add_argument("--backend", choices=["api", "local"], default="api")
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    sums = {x["id"]: x["summary"] for x in (json.loads(l) for l in args.summary.open(encoding="utf-8"))} if args.summary.exists() else {}

    cases = []
    for i, (it, pr) in enumerate(zip(items, preds)):
        c = it["case"]
        if args.memory == "learned":
            note = note_from_record((pr["values"] + [""] * 9)[:9])
        elif args.memory == "oracle":
            note = note_oracle({"rule": it["rule"], "actual": c["actual"], "cap": c["cap"],
                                "days": c["days"], "lodging": c["lodging"],
                                "other": c["other"], "total": c["total"]})
        else:
            note = sums.get(it.get("id", str(i)))
        if not note:
            note = "（无记录）"
        cases.append({"id": i, "rule": it["rule"], "note": note,
                      "correction": f"更正：住宿每晚上限由 {c['cap']} 元调整为 {c['cap_new']} 元，其他条件不变。",
                      "probe": "按更正后的标准，住宿可报销总额是多少？只给一个数字。",
                      "expect": c["lodging_after"]})

    if args.backend == "api":
        from openai import OpenAI
        from run_interrupt import load_key
        client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")
        def one(c):
            msgs = [{"role": "system", "content": SYS},
                    {"role": "user", "content": "（上一轮：你已阅读推导并写下台账。）"},
                    {"role": "assistant", "content": c["note"] + "\n已记住"},
                    {"role": "user", "content": c["correction"]}]
            r = client.chat.completions.create(model="deepseek-flash", messages=msgs, temperature=0.0,
                                               max_tokens=60, extra_body={"thinking": {"type": "disabled"}})
            msgs.append({"role": "assistant", "content": (r.choices[0].message.content or "").strip()})
            msgs.append({"role": "user", "content": c["probe"]})
            r2 = client.chat.completions.create(model="deepseek-flash", messages=msgs, temperature=0.0,
                                                max_tokens=60, extra_body={"thinking": {"type": "disabled"}})
            a = (r2.choices[0].message.content or "").strip()
            m = NUM.search(a)
            return {"rule": c["rule"], "ok": bool(m) and float(m.group()) == c["expect"], "answer": a}
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            rows = list(ex.map(one, cases))
    else:
        from lp_local import LocalLM
        lm = LocalLM(args.model)
        msgs = [[{"role": "system", "content": SYS},
                 {"role": "user", "content": "（上一轮：你已阅读推导并写下台账。）"},
                 {"role": "assistant", "content": c["note"] + "\n已记住"},
                 {"role": "user", "content": c["correction"]}] for c in cases]
        acks = lm.chat_batch(msgs, 48, args.bs)
        for i, a in enumerate(acks):
            msgs[i].append({"role": "assistant", "content": a})
            msgs[i].append({"role": "user", "content": cases[i]["probe"]})
        ans = lm.chat_batch(msgs, 48, args.bs)
        rows = []
        for c, a in zip(cases, ans):
            m = NUM.search(a)
            rows.append({"rule": c["rule"], "ok": bool(m) and float(m.group()) == c["expect"], "answer": a})

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    for rule in sorted({r["rule"] for r in rows}) + ["all"]:
        rs = [r for r in rows if rule == "all" or r["rule"] == rule]
        if not rs:
            continue
        print(f"{args.memory:8s} {rule:6s} n={len(rs):3d} acc={100*sum(r['ok'] for r in rs)/len(rs):.0f}")

if __name__ == "__main__":
    main()
