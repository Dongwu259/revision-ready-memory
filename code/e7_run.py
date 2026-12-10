#!/usr/bin/env python3
"""E7 评测：冻结台账 + 两个单费率探针，按「成对两半都对」计分。"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore", ROOT.parent / "eval", ROOT / "eval", ROOT / "code" / "eval"):
    if cand.exists(): sys.path.insert(0, str(cand))

SYS = "你是一个严谨的助手。严格按照要求回答，不要展开，不要解释。"
NUM = re.compile(r"-?\d[\d,]*")
PROBE = "按更正后的标准，不含税的售价（sale）是多少？只给一个数字。"

def clean(raw):
    return "\n".join(x.replace("<END>", "").strip() for x in (raw or "").splitlines() if x.strip())

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e7/test.jsonl"))
    ap.add_argument("--pred", type=Path, default=Path("e7/pred.jsonl"))
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--out", type=Path, default=Path("e7/read.jsonl"))
    ap.add_argument("--memory", choices=["writer", "oracle"], default="writer")
    args = ap.parse_args()
    from lp_local import LocalLM
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    lm = LocalLM(args.model)
    prompts, meta = [], []
    for it, pr in zip(items, preds):
        if args.memory == "oracle":
            c = it["case"]; st = it["stated"]
            note = (f"tag={c['tag']}\nrate_a={c['rate']}\nrate_b={c['rate']}\nvat={c['tax']}\n"
                    f"sale=tag*rate_{st}/100={c['sale']}\ntotal=sale*(100+vat)/100={c['total']}")
        else:
            note = clean(pr.get("raw", ""))
        for which, corr, exp in (("a", it["case"]["corr_a"], it["case"]["exp_a"]),
                                 ("b", it["case"]["corr_b"], it["case"]["exp_b"])):
            prompts.append([{"role": "system", "content": SYS},
                            {"role": "user", "content": "（上一轮：你已阅读推导并写下台账。）"},
                            {"role": "assistant", "content": note + "\n已记住"},
                            {"role": "user", "content": corr}])
            meta.append((it, which, exp))
    acks = lm.chat_batch(prompts, 48, args.bs)
    for i, a in enumerate(acks):
        prompts[i].append({"role": "assistant", "content": a})
        prompts[i].append({"role": "user", "content": PROBE})
    answers = lm.chat_batch(prompts, 48, args.bs)
    rows = []
    for (it, which, exp), a in zip(meta, answers):
        m = NUM.search(a); got = int(m.group()) if m else None
        rows.append({"pair": it["pair"], "stated": it["stated"], "which": which,
                     "ok": got == exp, "got": got, "exp": exp})
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    pair_ok = {}
    for r in rows:
        pair_ok.setdefault(r["pair"], [True, True])[0 if r["which"] == "a" else 1] &= r["ok"]
    n_pairs = len(pair_ok)
    both = sum(v[0] and v[1] for v in pair_ok.values())
    a_ok = sum(r["ok"] for r in rows if r["which"] == "a") / n_pairs
    b_ok = sum(r["ok"] for r in rows if r["which"] == "b") / n_pairs
    # 模板基线：永远用 rate_a
    tmpl = 0
    for it in items:
        c = it["case"]
        pred_a, pred_b = c["tag"] * 90 // 100, c["sale"]
        tmpl += (pred_a == c["exp_a"] and pred_b == c["exp_b"])
    print(f"pairs={n_pairs} pair_both_correct={100*both/n_pairs:.0f}% "
          f"probe_a={100*a_ok/n_pairs:.0f}% probe_b={100*b_ok/n_pairs:.0f}% "
          f"always-rate_a_template={100*tmpl/n_pairs:.0f}%")

if __name__ == "__main__":
    main()
