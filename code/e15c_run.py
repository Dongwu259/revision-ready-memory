#!/usr/bin/env python3
"""E3d 读者：天数更正后问住宿；记录抄答案率。"""
from __future__ import annotations
import argparse, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore", ROOT / "code" / "eval", ROOT / "eval"):
    if cand.exists(): sys.path.insert(0, str(cand))
sys.path.insert(0, str(ROOT / "benchmark"))
from e3_read import render_rule  # noqa: E402

SYS = "你是一个严谨的助手。严格按照要求回答，不要展开，不要解释。"
NUM = re.compile(r"-?\d[\d,]*")
FIELDS = ["actual_price", "cap", "days", "other", "budget",
          "lodging_rule", "lodging", "total_rule", "total"]

def f(x):
    try: return float(str(x).strip())
    except ValueError: return None

def note_of(rule, a, c, d, lod, other, tot, form="A", trace=""):
    if form == "A":
        head = f"住宿 = {render_rule(rule, a, c, d)} = {lod:g}"
    elif form == "B":
        head = (f"住宿 = 取实际价 {a:g} 与上限 {c:g} 的较小者 × {d:g} 天 = {lod:g}"
                if "min" in rule.lower() else f"住宿 = 按上限 {c:g} × {d:g} 天 = {lod:g}")
    elif form == "C":
        head = f"住宿 = {lod:g}"
    else:
        return trace
    return head + f"\n其他可报销 = {other:g}（不受本次更正影响）\n合计 = {lod:g} + {other:g} = {tot:g}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e3d/test.jsonl"))
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--grammar", type=Path, default=None)
    ap.add_argument("--summary", type=Path, default=Path("e3d/summaries.jsonl"))
    ap.add_argument("--memory", choices=["learned", "oracle", "free"], required=True)
    ap.add_argument("--backend", choices=["api", "local"], default="api")
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--form", default="A")
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    picks = {}
    if args.grammar and args.grammar.exists():
        picks = {g["id"]: g.get("picked") for g in (json.loads(l) for l in args.grammar.open(encoding="utf-8"))}
    sums = {s["id"]: s["summary"] for s in (json.loads(l) for l in args.summary.open(encoding="utf-8"))} if args.summary.exists() else {}

    cases = []
    for it, pr in zip(items, preds):
        c = it["case"]
        v = (pr["values"] + [""] * 9)[:9]
        a, cap, d, o, lod, tot = f(v[0]), f(v[1]), f(v[2]), f(v[3]), f(v[6]), f(v[8])
        if args.memory == "free":
            note = sums.get(it["id"], "（无记录）")
        elif args.memory == "oracle":
            gold_rule = c.get("rule") or ("min(actual_price,cap)*days" if it.get("hidden") == "min" else "cap*days")
            note = note_of(gold_rule, a or c["actual"], cap or c["cap"], d or c["days"],
                           lod if lod is not None else c["lodging"], o or c["other"], tot or c["total"],
                           args.form, it["prompt"].split("推导：\n", 1)[1].split("\n\n按下面字段", 1)[0])
        else:
            rule = picks.get(it["id"]) or v[5]
            note = note_of(rule, a or c["actual"], cap or c["cap"], d or c["days"],
                           lod if lod is not None else c["lodging"], o or c["other"], tot or c["total"],
                           args.form, it["prompt"].split("推导：\n", 1)[1].split("\n\n按下面字段", 1)[0])
        cases.append({"id": it["id"], "rule": it["rule"], "note": note,
                      "correction": it.get("correction") or (
                    f"更正：住宿每晚上限由 {c['cap']} 元调整为 {c['cap_new']} 元，其他条件不变。"),
                      "probe": "按更正后的标准，住宿可报销总额是多少？只给一个数字。",
                      "expect": c["lodging_after"], "copy_value": c["lodging"]})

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
            m = NUM.search(a); got = float(m.group()) if m else None
            return {"rule": c["rule"], "ok": got == c["expect"], "copy": got == c["copy_value"], "answer": a}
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
            m = NUM.search(a); got = float(m.group()) if m else None
            rows.append({"rule": c["rule"], "ok": got == c["expect"], "copy": got == c["copy_value"], "answer": a})

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    for rule in sorted({r["rule"] for r in rows}) + ["all"]:
        rs = [r for r in rows if rule == "all" or r["rule"] == rule]
        print(f"{args.memory:8s} {rule:6s} n={len(rs):3d} acc={100*sum(r['ok'] for r in rs)/len(rs):.0f} "
              f"copy={100*sum(r['copy'] for r in rs)/len(rs):.0f}")

if __name__ == "__main__":
    main()
