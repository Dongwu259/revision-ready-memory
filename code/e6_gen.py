#!/usr/bin/env python3
"""E6：训练「陌生族 + 名字引用」的写者。

训练族：travel / config / shipping（各带 2 套字段名变体）；
测试族：pricing（全新关系），字段名也换成变体，逼写者从 trace 里抄名字。
台账目标一律引用名称，不把数字折进算式；指令里明确要求。
"""
from __future__ import annotations
import argparse, json, random
from pathlib import Path

INSTRUCTION = ("从下面的推导里抽取一条可重算的台账。\n"
               "每行一条：前提写成 `名称=数值`；派生写成 `名称=算式=数值`。\n"
               "算式中必须引用前面出现过的**名称**，不要把数值直接写进算式。\n"
               "只允许 + - * / min max floor、整数常数、以及前面出现过的名称。不要解释。\n\n推导：\n")

TRAVEL = [
    {"actual_price": "actual_price", "cap": "cap", "days": "days", "other": "other"},
    {"actual_price": "price_actual", "cap": "ceiling", "days": "nights", "other": "misc"},
]
CONFIG = [
    {"rpm": "rpm", "divisor": "divisor", "cap": "cap"},
    {"rpm": "requests_pm", "divisor": "divisor_n", "cap": "page_cap"},
]
SHIP = [
    {"weight": "weight", "rate": "rate", "base": "base"},
    {"weight": "kg", "rate": "per_kg", "base": "base_fee"},
]
PRICING = [
    {"list_price": "tag_price", "discount": "off_pct", "tax": "vat"},
]

def travel(rng, names):
    cap = rng.choice([400, 450, 500]); actual = cap + rng.choice([40, 90, 150])
    days = rng.randint(3, 7); other = rng.choice([1200, 1500, 2100])
    lodging = min(actual, cap) * days; total = lodging + other
    n = names
    trace = (f"住宿每晚上限 {cap} 元（{n['cap']}），实际价 {actual} 元/晚（{n['actual_price']}），出差 {days} 天（{n['days']}）；"
             f"住宿 = min({n['actual_price']}, {n['cap']}) × {n['days']}。其他报销 {other} 元（{n['other']}）；"
             f"住宿 {lodging} 元，合计 = 住宿 + {n['other']} = {total} 元。")
    ledger = (f"{n['actual_price']}={actual}\n{n['cap']}={cap}\n{n['days']}={days}\n{n['other']}={other}\n"
              f"lodging=min({n['actual_price']},{n['cap']})*{n['days']}={lodging}\ntotal=lodging+{n['other']}={total}")
    return {"family": "travel", "prompt": INSTRUCTION + trace, "response": ledger + "\n<END>",
            "case": {"names": n, "premise": {"actual_price": actual, "cap": cap, "days": days, "other": other},
                     "rule": {"lodging": f"min({n['actual_price']},{n['cap']})*{n['days']}",
                              "total": f"lodging+{n['other']}"},
                     "values": {"lodging": lodging, "total": total}}}

def config(rng, names):
    rpm = rng.choice([240, 360, 480, 600]); div = rng.choice([4, 6, 8]); cap = rng.choice([60, 100, 120])
    page = min(rpm // div, cap); burst = page * 2
    n = names
    trace = (f"分页大小 = min(floor({n['rpm']} / {n['divisor']}), {n['cap']})；当前 {n['rpm']} 为 {rpm}，{n['divisor']} 为 {div}，"
             f"{n['cap']} 为 {cap}；分页 {page} 条。突发额度 = page × 2，为 {burst} 条。")
    ledger = (f"{n['rpm']}={rpm}\n{n['divisor']}={div}\n{n['cap']}={cap}\n"
              f"page=min(floor({n['rpm']}/{n['divisor']}),{n['cap']})={page}\nburst=page*2={burst}")
    return {"family": "config", "prompt": INSTRUCTION + trace, "response": ledger + "\n<END>",
            "case": {"names": n, "premise": {"rpm": rpm, "divisor": div, "cap": cap},
                     "rule": {"page": f"min(floor({n['rpm']}/{n['divisor']}),{n['cap']})", "burst": "page*2"},
                     "values": {"page": page, "burst": burst}}}

def ship(rng, names):
    w = rng.choice([2, 3, 5, 8]); rate = rng.choice([10, 12, 15]); base = rng.choice([20, 30, 50])
    cost = w * rate + base; total = cost * 2
    n = names
    trace = (f"运费 = {n['weight']} × {n['rate']} + {n['base']}；{n['weight']} 为 {w}，{n['rate']} 为 {rate}，"
             f"{n['base']} 为 {base}，运费 {cost} 元。往返总费用 = 运费 × 2 = {total} 元。")
    ledger = (f"{n['weight']}={w}\n{n['rate']}={rate}\n{n['base']}={base}\n"
              f"cost={n['weight']}*{n['rate']}+{n['base']}={cost}\ntotal=cost*2={total}")
    return {"family": "shipping", "prompt": INSTRUCTION + trace, "response": ledger + "\n<END>",
            "case": {"names": n, "premise": {"weight": w, "rate": rate, "base": base},
                     "rule": {"cost": f"{n['weight']}*{n['rate']}+{n['base']}", "total": "cost*2"},
                     "values": {"cost": cost, "total": total}}}

def pricing(rng, names):
    lst = rng.choice([800, 1200, 1500, 2000]); disc = rng.choice([85, 90, 95]); tax = rng.choice([6, 8, 10])
    price = lst * disc // 100; total = price * (100 + tax) // 100
    n = names
    trace = (f"商品标价 {lst} 元（{n['list_price']}），折扣 {disc}%（{n['discount']}）；售价 = {n['list_price']} × {n['discount']} ÷ 100。"
             f"税率 {tax}%（{n['tax']}），含税总价 = 售价 × (100 + {n['tax']}) ÷ 100。售价 {price} 元，总价 {total} 元。")
    ledger = (f"{n['list_price']}={lst}\n{n['discount']}={disc}\n{n['tax']}={tax}\n"
              f"price={n['list_price']}*{n['discount']}/100={price}\ntotal=price*(100+{n['tax']})/100={total}")
    return {"family": "pricing", "prompt": INSTRUCTION + trace, "response": ledger + "\n<END>",
            "case": {"names": n, "premise": {"list_price": lst, "discount": disc, "tax": tax},
                     "rule": {"price": f"{n['list_price']}*{n['discount']}/100",
                              "total": f"price*(100+{n['tax']})/100"},
                     "values": {"price": price, "total": total}}}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=int, default=2400)
    ap.add_argument("--test", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--out-dir", type=Path, default=Path("e6"))
    args = ap.parse_args()
    rng = random.Random(args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    train = []
    for i in range(args.train):
        fam = i % 3
        if fam == 0: train.append(travel(rng, rng.choice(TRAVEL)))
        elif fam == 1: train.append(config(rng, rng.choice(CONFIG)))
        else: train.append(ship(rng, rng.choice(SHIP)))
    test = [pricing(rng, PRICING[0]) for _ in range(args.test)]
    for name, data in (("train", train), ("test_new", test)):
        with (args.out_dir / f"{name}.jsonl").open("w") as fh:
            for r in data:
                r["split"] = "train"
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(name, len(data))
    print(train[0]["response"]); print(); print(test[0]["response"])

if __name__ == "__main__":
    main()
