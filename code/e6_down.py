#!/usr/bin/env python3
"""E6 下游：名字引用台账 → 折扣更正 → 问售价；对比模型台账与 oracle 台账。"""
from __future__ import annotations
import argparse, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore", ROOT.parent / "eval", ROOT / "eval", ROOT / "code" / "eval"):
    if cand.exists(): sys.path.insert(0, str(cand))

SYS = "你是一个严谨的助手。严格按照要求回答，不要展开，不要解释。"
NUM = re.compile(r"-?\d[\d,]*")

def clean(raw):
    return "\n".join(x.replace("<END>", "").strip() for x in (raw or "").splitlines() if x.strip())

def oracle_ledger(case):
    p = case["premise"]; n = case["names"]; v = case["values"]
    return (f"{n['list_price']}={p['list_price']}\n{n['discount']}={p['discount']}\n{n['tax']}={p['tax']}\n"
            f"price={case['rule']['price']}={v['price']}\ntotal={case['rule']['total']}={v['total']}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e6/test_new.jsonl"))
    ap.add_argument("--pred", type=Path, default=Path("e6/pred_new.jsonl"))
    ap.add_argument("--memory", choices=["model", "oracle"], default="model")
    ap.add_argument("--backend", choices=["api", "local"], default="local")
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    cases = []
    for it, pr in zip(items, preds):
        c = it["case"]; n = c["names"]
        note = clean(pr.get("raw", "")) if args.memory == "model" else oracle_ledger(c)
        cases.append({"note": note,
                      "correction": f"更正：折扣（{n['discount']}）由 {c['premise']['discount']} 调整为 90，其他条件不变。",
                      "probe": "按更正后的折扣，售价是多少？只给一个数字。",
                      "expect": c["premise"]["list_price"] * 90 // 100,
                      "old": c["values"]["price"]})
    if args.backend == "api":
        from openai import OpenAI
        from run_interrupt import load_key
        client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")
        def one(c):
            msgs = [{"role":"system","content":SYS},{"role":"user","content":"（上一轮：你已阅读推导并写下台账。）"},
                    {"role":"assistant","content":c["note"]+"\n已记住"},{"role":"user","content":c["correction"]}]
            r = client.chat.completions.create(model="deepseek-flash", messages=msgs, temperature=0.0,
                                               max_tokens=60, extra_body={"thinking":{"type":"disabled"}})
            msgs.append({"role":"assistant","content":(r.choices[0].message.content or "").strip()})
            msgs.append({"role":"user","content":c["probe"]})
            r2 = client.chat.completions.create(model="deepseek-flash", messages=msgs, temperature=0.0,
                                                max_tokens=60, extra_body={"thinking":{"type":"disabled"}})
            return (r2.choices[0].message.content or "").strip()
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            answers = list(ex.map(one, cases))
    else:
        from lp_local import LocalLM
        lm = LocalLM(args.model)
        msgs = [[{"role":"system","content":SYS},{"role":"user","content":"（上一轮：你已阅读推导并写下台账。）"},
                 {"role":"assistant","content":c["note"]+"\n已记住"},{"role":"user","content":c["correction"]}] for c in cases]
        acks = lm.chat_batch(msgs, 48, args.bs)
        for i, a in enumerate(acks):
            msgs[i].append({"role":"assistant","content":a})
            msgs[i].append({"role":"user","content":cases[i]["probe"]})
        answers = lm.chat_batch(msgs, 48, args.bs)
    ok = copy = 0
    for c, a in zip(cases, answers):
        m = NUM.search(a); got = float(m.group()) if m else None
        ok += got == c["expect"]; copy += got == c["old"]
    print(f"{args.memory:6s} n={len(cases)} acc={100*ok/len(cases):.0f} stale_copy={100*copy/len(cases):.0f}")

if __name__ == "__main__":
    main()
