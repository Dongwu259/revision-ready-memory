#!/usr/bin/env python3
"""E5：陌生 trace 的端到端——训练两个算式族，零样本测第三个（新字段名、新关系）。

台账是通用格式：每行 `名称=数值`（前提）或 `名称=算式=数值`（派生），
算式只允许 + - * / min max floor、整数常数、以及前面出现过的名称。
"""
from __future__ import annotations
import argparse, json, random
from pathlib import Path

INSTRUCTION = ("从下面的推导里抽取一条可重算的台账。\n"
               "每行一条：前提写成 `名称=数值`；派生写成 `名称=算式=数值`。\n"
               "算式只允许 + - * / min max floor、整数常数、以及前面出现过的名称。\n"
               "不要解释，不要多余文字。\n\n推导：\n")

def travel(rng):
    cap = rng.choice([400, 450, 500]); actual = cap + rng.choice([40, 90, 150])
    days = rng.randint(3, 7); other = rng.choice([1200, 1500, 2100])
    lodging = min(actual, cap) * days; total = lodging + other
    trace = (f"住宿每晚上限 {cap} 元，实际价 {actual} 元/晚，出差 {days} 天；住宿 = min(实际价, 上限) × 天数。"
             f"其他报销 {other} 元；合计 = 住宿 + 其他。住宿 {lodging} 元，合计 {total} 元。")
    ledger = f"actual_price={actual}\ncap={cap}\ndays={days}\nother={other}\nlodging=min(actual_price,cap)*days={lodging}\ntotal=lodging+other={total}"
    return {"family": "travel", "prompt": INSTRUCTION + trace, "response": ledger + "\n<END>",
            "case": {"premise": {"actual_price": actual, "cap": cap, "days": days, "other": other},
                     "rule": {"lodging": "min(actual_price,cap)*days", "total": "lodging+other"},
                     "values": {"lodging": lodging, "total": total}}}

def config(rng):
    rpm = rng.choice([240, 360, 480, 600]); div = rng.choice([4, 6, 8]); cap = rng.choice([60, 100, 120])
    page = min(rpm // div, cap); burst = page * 2
    trace = (f"分页大小 = min(floor(RPM / {div}), {cap})；当前 RPM 为 {rpm}，分页 {page} 条。"
             f"突发额度 = 分页 × 2，为 {burst} 条。")
    ledger = f"rpm={rpm}\ndivisor={div}\ncap={cap}\npage=min(floor(rpm/divisor),cap)={page}\nburst=page*2={burst}"
    return {"family": "config", "prompt": INSTRUCTION + trace, "response": ledger + "\n<END>",
            "case": {"premise": {"rpm": rpm, "divisor": div, "cap": cap},
                     "rule": {"page": "min(floor(rpm/divisor),cap)", "burst": "page*2"},
                     "values": {"page": page, "burst": burst}}}

def pricing(rng):
    lst = rng.choice([800, 1200, 1500, 2000]); disc = rng.choice([85, 90, 95]); tax = rng.choice([6, 8, 10])
    price = lst * disc // 100; total = price * (100 + tax) // 100
    trace = (f"商品标价 {lst} 元，折扣 {disc}%（售价 = 标价 × 折扣 ÷ 100）；"
             f"税率为 {tax}%，含税总价 = 售价 × (100 + 税率) ÷ 100。售价 {price} 元，总价 {total} 元。")
    ledger = (f"list_price={lst}\ndiscount={disc}\ntax={tax}\n"
              f"price=list_price*discount/100={price}\ntotal=price*(100+tax)/100={total}")
    return {"family": "pricing", "prompt": INSTRUCTION + trace, "response": ledger + "\n<END>",
            "case": {"premise": {"list_price": lst, "discount": disc, "tax": tax},
                     "rule": {"price": "list_price*discount/100", "total": "price*(100+tax)/100"},
                     "values": {"price": price, "total": total}}}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=int, default=1200)
    ap.add_argument("--test", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--out-dir", type=Path, default=Path("e5"))
    args = ap.parse_args()
    rng = random.Random(args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    train = [travel(rng) if i % 2 == 0 else config(rng) for i in range(args.train)]
    test = [pricing(rng) for _ in range(args.test)]
    for name, data in (("train", train), ("test_new", test)):
        with (args.out_dir / f"{name}.jsonl").open("w") as fh:
            for r in data:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(name, len(data))
    print(train[0]["response"]); print(test[0]["response"])

if __name__ == "__main__":
    main()
