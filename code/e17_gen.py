#!/usr/bin/env python3
"""E17: replication of the note-format ablation across data seeds and wording variants.

Why: E16 established the 2x2 on one 100-item draw with three label templates in a
fixed operand order. E17 asks whether the +40 (rule vs selected value) and the -18
(rule with vs without operand labels) survive three independent draws, two new
label templates, and a reversed operand order.

Arms (same information budget per item, rendered deterministically from ground truth):
  sel     selected value, operands restated with labels, no operator
  cmp     sel + the comparison clause (which operand was taken)
  rule    operator + operand labels        min(actual 520, cap 450) x 4 days
  nrule   operator, operands unlabeled     min(520, 450) x 4 days

Output: one jsonl per seed under --out-dir, schema compatible with f1_run.py
(--field hotel).

Usage: python3 e17_gen.py --out-dir e17
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

TIERS = {"A": (800, 3000), "B": (600, 2200), "C": (450, 1800)}
PER_DIEM = 150

LABELS = {
    "t1": {"hotel": "住宿可报销总额", "per": "餐补总额", "total": "可报销合计", "cap": "上限"},
    "t2": {"hotel": "房费可报销额", "per": "伙食补助", "total": "报销总额", "cap": "上限"},
    "t3": {"hotel": "住宿报销金额", "per": "餐费补贴", "total": "应报销金额", "cap": "上限"},
    "t4": {"hotel": "住宿报销额", "per": "餐补", "total": "合计报销", "cap": "报销上限"},
    "t5": {"hotel": "住宿费用可报额度", "per": "每日餐补合计", "total": "报销总计", "cap": "每晚报销上限"},
}


def truth(tier: str, days: int, rate: int, flight: int, cap: int) -> dict:
    hcap, fcap = TIERS[tier]
    hotel = min(rate, cap) * days
    per = PER_DIEM * days
    paid_flight = min(flight, fcap)
    return {"hotel": hotel, "per": per, "flight": paid_flight, "total": hotel + per + paid_flight}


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
    else:
        cap_new = cap + rng.randrange(100, 400, 10)

    old = truth(tier, days, rate, flight, cap)
    new = truth(tier, days, rate, flight, cap_new)
    if old["total"] == new["total"] or cap_new == cap:
        return make_case(rng, want_switch)

    switch = kind in ("cap_to_rate", "rate_to_cap")
    assert switch == want_switch
    return {"tier": tier, "days": days, "rate": rate, "flight": flight,
            "cap": cap, "cap_new": cap_new, "kind": kind, "switch": switch,
            "old": old, "new": new}


def render(case: dict, lab: dict, order: str) -> dict[str, str]:
    """Four arms. order='price_first' puts actual_price first, 'cap_first' reverses it."""
    d, r, f, cap = case["days"], case["rate"], case["flight"], case["cap"]
    fcap = TIERS[case["tier"]][1]
    old = case["old"]
    sel, sel_f = min(r, cap), min(f, fcap)
    op = ">" if r > cap else "<"

    if order == "price_first":
        rule_op = f"min(实际价 {r}, {lab['cap']} {cap})"
        nrule_op = f"min({r}, {cap})"
    else:
        rule_op = f"min({lab['cap']} {cap}, 实际价 {r})"
        nrule_op = f"min({cap}, {r})"

    tail = [f"{lab['per']} = {PER_DIEM} × {d} 天 = {old['per']}",
            f"机票 = {sel_f}（实际价 {f}，{lab['cap']} {fcap}）",
            f"{lab['total']} = {old['hotel']} + {old['per']} + {old['flight']} = {old['total']}"]
    tail_nolabel = [f"{lab['per']} = {PER_DIEM} × {d} 天 = {old['per']}",
                    f"机票 = min({f}, {fcap}) = {old['flight']}",
                    f"{lab['total']} = {old['hotel']} + {old['per']} + {old['flight']} = {old['total']}"]

    sel_lines = [f"{lab['hotel']} = {sel} × {d} 天 = {old['hotel']}（实际价 {r}，{lab['cap']} {cap}）"] + tail
    cmp_lines = [f"{lab['hotel']} = {sel} × {d} 天 = {old['hotel']}（{r} {op} {cap}，取 {sel}）"] + tail
    rule_lines = [f"{lab['hotel']} = {rule_op} × {d} 天 = {old['hotel']}"] + tail
    nrule_lines = [f"{lab['hotel']} = {nrule_op} × {d} 天 = {old['hotel']}"] + tail_nolabel

    return {"sel": "\n".join(sel_lines), "cmp": "\n".join(cmp_lines),
            "rule": "\n".join(rule_lines), "nrule": "\n".join(nrule_lines)}


def build(seed: int, n: int) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    tpl_names = list(LABELS)
    for i in range(n):
        want = (i % 2 == 0)
        case = make_case(rng, want)
        tpl = tpl_names[i % len(tpl_names)]
        order = "price_first" if (i // len(tpl_names)) % 2 == 0 else "cap_first"
        lab = LABELS[tpl]
        notes = render(case, lab, order)
        new = case["new"]
        rows.append({
            "id": f"e17-{seed}-{i:03d}",
            "seed": seed,
            "domain": "planning",
            "template": tpl,
            "order": order,
            "switch": case["switch"],
            "kind": case["kind"],
            "case": {k: case[k] for k in ("tier", "days", "rate", "flight", "cap", "cap_new")},
            "old": case["old"],
            "new": new,
            "notes": notes,
            "chars": {k: len(v) for k, v in notes.items()},
            "correction": (f"更正：{case['tier']} 档住宿每晚上限由 {case['cap']} 元调整为 "
                           f"{case['cap_new']} 元，其他条件不变。"),
            "probe": (f"按更正后的标准，{lab['hotel']}、{lab['per']}、{lab['total']} 分别是多少？"
                      f"只给三个数字，不要写算式，不要写单位。"),
            "expect": [new["hotel"], new["per"], new["total"]],
            "probe_hotel": (f"按更正后的标准，{lab['hotel']} 是多少？"
                            f"只给一个数字，不要写算式，不要写单位。"),
            "expect_hotel": [new["hotel"]],
            "stale_values": [case["old"]["hotel"], case["old"]["total"]],
        })
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="20261213,20261214,20261215")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--out-dir", type=Path, default=Path("e17"))
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for seed in [int(x) for x in args.seeds.split(",")]:
        rows = build(seed, args.n)
        path = args.out_dir / f"items_{seed}.jsonl"
        with path.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        sw = sum(r["switch"] for r in rows)
        lens = {k: sum(r["chars"][k] for r in rows) / len(rows) for k in ("sel", "cmp", "rule", "nrule")}
        print(f"{path}: {len(rows)} items, {sw} switch / {len(rows)-sw} stay, "
              + " ".join(f"{k}={v:.0f}" for k, v in lens.items()))


if __name__ == "__main__":
    main()
