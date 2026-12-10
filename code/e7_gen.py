#!/usr/bin/env python3
"""E7：成对 pricing trace——数值与初值完全相同，只有「哪条费率决定售价」不同。

每对两条：A 说售价 = tag × rate_a ÷ 100；B 说售价 = tag × rate_b ÷ 100。
初值 rate_a = rate_b = 85，所以初始售价相同。冻结台账后分别改 rate_a、rate_b 各问一次；
固定模板（永远用 rate_a 或永远用 rate_b）只可能过一半。
"""
from __future__ import annotations
import argparse, json, random
from pathlib import Path

INSTRUCTION = ("从下面的推导里抽取一条可重算的台账。\n"
               "每行一条：前提写成 `名称=数值`；派生写成 `名称=算式=数值`。\n"
               "算式中必须引用前面出现过的名称，不要把数值直接写进算式。\n\n推导：\n")

def make(rng, stated):
    tag = rng.choice([1000, 1200, 1500]); rate = 85; tax = rng.choice([8, 10])
    sale = tag * rate // 100; total = sale * (100 + tax) // 100
    trace = (f"商品标价 {tag} 元（tag）；费率 rate_a=85，rate_b=85。"
             f"售价 = tag × rate_{stated} ÷ 100 = {sale} 元。"
             f"税率 {tax}%（vat），总价 = 售价 × (100 + vat) ÷ 100 = {total} 元。")
    ledger = (f"tag={tag}\nrate_a={rate}\nrate_b={rate}\nvat={tax}\n"
              f"sale=tag*rate_{stated}/100={sale}\ntotal=sale*(100+vat)/100={total}")
    exp1 = tag * 90 // 100 if stated == "a" else sale   # 改 rate_a
    exp2 = tag * 90 // 100 if stated == "b" else sale   # 改 rate_b
    return {"stated": stated, "prompt": INSTRUCTION + trace, "response": ledger + "\n<END>",
            "case": {"tag": tag, "rate": rate, "tax": tax, "sale": sale, "total": total,
                     "corr_a": "更正：费率 rate_a 由 85 调整为 90，其他条件不变。",
                     "corr_b": "更正：费率 rate_b 由 85 调整为 90，其他条件不变。",
                     "exp_a": exp1, "exp_b": exp2},
            "split": "train"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261202)
    ap.add_argument("--out", type=Path, default=Path("e7/test.jsonl"))
    args = ap.parse_args()
    rng = random.Random(args.seed)
    rows = []
    for i in range(args.pairs):
        tag = rng.choice([1000, 1200, 1500]); tax = rng.choice([8, 10])
        for stated in ("a", "b"):
            # 同一对必须同 tag/tax：先固定再用
            pass
        a = make(rng, "a"); b = dict(a); b["stated"] = "b"
        # 用同一组数值重建 B
        tag = a["case"]["tag"]; tax = a["case"]["tax"]; rate = 85
        sale = tag * rate // 100; total = sale * (100 + tax) // 100
        trace = (f"商品标价 {tag} 元（tag）；费率 rate_a=85，rate_b=85。"
                 f"售价 = tag × rate_b ÷ 100 = {sale} 元。"
                 f"税率 {tax}%（vat），总价 = 售价 × (100 + vat) ÷ 100 = {total} 元。")
        b = {"stated": "b", "prompt": INSTRUCTION + trace,
             "response": (f"tag={tag}\nrate_a=85\nrate_b=85\nvat={tax}\n"
                          f"sale=tag*rate_b/100={sale}\ntotal=sale*(100+vat)/100={total}") + "\n<END>",
             "case": {"tag": tag, "rate": 85, "tax": tax, "sale": sale, "total": total,
                      "corr_a": "更正：费率 rate_a 由 85 调整为 90，其他条件不变。",
                      "corr_b": "更正：费率 rate_b 由 85 调整为 90，其他条件不变。",
                      "exp_a": sale, "exp_b": tag * 90 // 100},
             "split": "train"}
        a["pair"] = i; b["pair"] = i
        rows += [a, b]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("wrote", len(rows), "items =", args.pairs, "pairs")
    print(rows[0]["prompt"].split("推导：\n")[1][:100])

if __name__ == "__main__":
    main()
