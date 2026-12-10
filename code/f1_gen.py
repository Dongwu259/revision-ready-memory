#!/usr/bin/env python3
"""F1：配对、长度对齐的「比较型 vs 公式型」消融（审稿建议 1）。

设计要点：
- 100 道**新**题，三种措辞模板（避免复用旧题）；
- 一半题在更正后「换边」（实际价与上限谁绑定发生变化），一半不换；
- 每条 T1 记忆被确定性地渲染成三种笔记，操作数、算式、结果完全相同：
    cmp       写明比较关系与本次取值（650 > 450，取 450）
    ctl       只有算式，不写比较（更短）
    ctl_pad   同样不写比较，但用括号复述同一批操作数（长度对齐）
  三者都不经过模型生成，避免写者方差；
- 更正文本、追问、期望值都由真值算出。

用法：
  python3 f1_gen.py --out f1_items.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

TIERS = {"A": (800, 3000), "B": (600, 2200), "C": (450, 1800)}  # 住宿上限/晚, 机票上限
PER_DIEM = 150

LABELS = {
    "t1": {"hotel": "住宿可报销总额", "per": "餐补总额", "total": "可报销合计", "cap": "上限"},
    "t2": {"hotel": "房费可报销额", "per": "伙食补助", "total": "报销总额", "cap": "上限"},
    "t3": {"hotel": "住宿报销金额", "per": "餐费补贴", "total": "应报销金额", "cap": "上限"},
}


def truth(tier: str, days: int, rate: int, flight: int, cap: int) -> dict:
    hcap, fcap = TIERS[tier]
    hotel = min(rate, cap) * days
    per = PER_DIEM * days
    paid_flight = min(flight, fcap)
    return {"hotel": hotel, "per": per, "flight": paid_flight,
            "total": hotel + per + paid_flight}


def make_case(rng: random.Random, want_switch: bool) -> dict:
    tier = rng.choice("ABC")
    cap, fcap = TIERS[tier]
    days = rng.randint(3, 8)
    rate = rng.randrange(cap + 50, 1000, 10) if rng.random() < 0.5 else rng.randrange(300, cap, 10)
    flight = rng.randrange(900, 3400, 100)
    binds_cap = rate > cap

    if binds_cap:
        kind = rng.choice(["cap_to_rate", "stay_cap"]) if want_switch else "stay_cap"
        if want_switch and kind == "stay_cap":
            kind = "cap_to_rate"
    else:
        kind = rng.choice(["rate_to_cap", "stay_rate"]) if want_switch else "stay_rate"
        if want_switch and kind == "stay_rate":
            kind = "rate_to_cap"

    if kind == "cap_to_rate":
        cap_new = rate + rng.randrange(60, 260, 10)
    elif kind == "stay_cap":
        cap_new = max(100, cap - rng.randrange(60, 200, 10))
    elif kind == "rate_to_cap":
        cap_new = max(100, rate - rng.randrange(60, 200, 10))
    else:  # stay_rate
        cap_new = cap + rng.randrange(100, 400, 10)

    old = truth(tier, days, rate, flight, cap)
    new = truth(tier, days, rate, flight, cap_new)
    if old["total"] == new["total"] or cap_new == cap:
        return make_case(rng, want_switch)

    switch = kind in ("cap_to_rate", "rate_to_cap")
    assert switch == want_switch, (kind, want_switch)
    return {"tier": tier, "days": days, "rate": rate, "flight": flight,
            "cap": cap, "cap_new": cap_new, "kind": kind, "switch": switch,
            "old": old, "new": new}


def notes(case: dict, lab: dict) -> dict[str, str]:
    """三个臂，操作数与结果相同：
    cmp  选中值乘法 + 比较与选择   （A）
    pad  选中值乘法 + 中性复述     （B'，与 A 等长）
    min  只用 min() 公式            （C，原 struct 形态）
    """
    d, r, f, cap = case["days"], case["rate"], case["flight"], case["cap"]
    fcap = TIERS[case["tier"]][1]
    old = case["old"]
    sel, sel_f = min(r, cap), min(f, fcap)
    cmp_lines = [
        f"{lab['hotel']} = {sel} × {d} 天 = {old['hotel']}（{r} {'>' if r > cap else '<'} {cap}，取 {sel}）",
        f"{lab['per']} = {PER_DIEM} × {d} 天 = {old['per']}",
        f"机票 = {sel_f}（{f} {'>' if f > fcap else '<'} {fcap}，取 {sel_f}）",
        f"{lab['total']} = {old['hotel']} + {old['per']} + {old['flight']} = {old['total']}",
    ]
    pad_lines = [
        f"{lab['hotel']} = {sel} × {d} 天 = {old['hotel']}（实际价 {r}，{lab['cap']} {cap}）",
        f"{lab['per']} = {PER_DIEM} × {d} 天 = {old['per']}",
        f"机票 = {sel_f}（实际价 {f}，{lab['cap']} {fcap}）",
        f"{lab['total']} = {old['hotel']} + {old['per']} + {old['flight']} = {old['total']}",
    ]
    min_lines = [
        f"{lab['hotel']} = min(实际价 {r}, {lab['cap']} {cap}) × {d} 天 = {old['hotel']}",
        f"{lab['per']} = {PER_DIEM} × {d} 天 = {old['per']}",
        f"机票 = min(实际价 {f}, {lab['cap']} {fcap}) = {old['flight']}",
        f"{lab['total']} = {old['hotel']} + {old['per']} + {old['flight']} = {old['total']}",
    ]
    return {"cmp": "\n".join(cmp_lines), "pad": "\n".join(pad_lines), "min": "\n".join(min_lines)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261118)
    ap.add_argument("--out", type=Path, default=Path("f1_items.jsonl"))
    args = ap.parse_args()

    rng = random.Random(args.seed)
    rows = []
    n_switch = 0
    tpl_names = list(LABELS)
    for i in range(args.n):
        want = (i % 2 == 0)
        case = make_case(rng, want)
        n_switch += case["switch"]
        tpl = tpl_names[i % len(tpl_names)]
        lab = LABELS[tpl]
        n = notes(case, lab)
        new = case["new"]
        rows.append({
            "id": f"f1-{i:03d}",
            "domain": "planning",
            "template": tpl,
            "switch": case["switch"],
            "kind": case["kind"],
            "case": {k: case[k] for k in ("tier", "days", "rate", "flight", "cap", "cap_new")},
            "old": case["old"],
            "new": new,
            "notes": n,
            "chars": {k: len(v) for k, v in n.items()},
            "correction": (f"更正：{case['tier']} 档住宿每晚上限由 {case['cap']} 元调整为 "
                           f"{case['cap_new']} 元，其他条件不变。"),
            "probe": (f"按更正后的标准，{lab['hotel']}、{lab['per']}、{lab['total']} 分别是多少？"
                      f"只给三个数字，不要写算式，不要写单位。"),
            "expect": [new["hotel"], new["per"], new["total"]],
            # F1′：只问变更字段，去掉三项加法，隔离记忆格式本身
            "probe_hotel": (f"按更正后的标准，{lab['hotel']} 是多少？"
                            f"只给一个数字，不要写算式，不要写单位。"),
            "expect_hotel": [new["hotel"]],
            "stale_values": [case["old"]["hotel"], case["old"]["total"]],
        })

    with args.out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    sw = sum(r["switch"] for r in rows)
    print(f"wrote {len(rows)} items ({sw} switch / {len(rows)-sw} stay) -> {args.out}")
    for k in ("cmp", "pad", "min"):
        vals = [r["chars"][k] for r in rows]
        print(f"  {k:8s} chars mean {sum(vals)/len(vals):.1f} min {min(vals)} max {max(vals)}")


if __name__ == "__main__":
    main()
