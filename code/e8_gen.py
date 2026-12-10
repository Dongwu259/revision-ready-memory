#!/usr/bin/env python3
"""E8：学习式台账修订器的数据生成。

输入：当前台账（前提 + 规则行 + 派生值）+ 一条更正（可能改一个/两个前提，或改无关备注）。
输出：更正后的台账（规则行不变，只改受影响的前提与派生值）。

包含：
- 单前提更正、双前提更正、无关字段（no-op）更正；
- 3 步级联：每一步的输入是上一步的输出；
- 4 个算术族：travel/config/pricing（训练），shipping（OOD 测试）。

用法：python3 e8_gen.py --out-dir e8
"""
from __future__ import annotations
import argparse, json, random
from pathlib import Path

INSTRUCTION = ("下面是当前台账和一条更正。输出更正后的台账：格式与输入相同；"
               "只改需要改的前提和派生值；规则行保持不变。\n\n台账：\n{ledger}\n\n{correction}\n\n输出：\n")

# 每族：前提顺序、派生（名称 -> 依赖的前提）、规则行模板、取值域
FAMILIES = {
    "travel": {
        "premises": ["actual_price", "cap", "days", "other"],
        "rules": [("lodging", ["actual_price", "cap", "days"]),
                  ("total", ["lodging", "other"])],
        "rule_text": {"lodging": "min(actual_price,cap)*days", "total": "lodging+other"},
        "sample": {"actual_price": lambda r: r.choice([420, 480, 520, 560, 620]),
                   "cap": lambda r: r.choice([400, 450, 500, 550]),
                   "days": lambda r: r.randint(3, 9),
                   "other": lambda r: r.choice([1200, 1500, 1700, 2100, 2500])},
        "corr": {"actual_price": "实际价", "cap": "每晚上限", "days": "出差天数", "other": "其他报销"},
    },
    "config": {
        "premises": ["rpm", "divisor", "cap"],
        "rules": [("page", ["rpm", "divisor", "cap"]), ("burst", ["page"])],
        "rule_text": {"page": "min(floor(rpm/divisor),cap)", "burst": "page*2"},
        "sample": {"rpm": lambda r: r.choice([240, 300, 360, 480, 600]),
                   "divisor": lambda r: r.choice([4, 6, 8]),
                   "cap": lambda r: r.choice([60, 80, 100, 120])},
        "corr": {"rpm": "RPM", "divisor": "除数", "cap": "分页上限"},
    },
    "pricing": {
        "premises": ["list_price", "discount", "tax"],
        "rules": [("price", ["list_price", "discount"]), ("total", ["price", "tax"])],
        "rule_text": {"price": "list_price*discount/100", "total": "price*(100+tax)/100"},
        "sample": {"list_price": lambda r: r.choice([800, 1000, 1200, 1500, 2000]),
                   "discount": lambda r: r.choice([85, 90, 95]),
                   "tax": lambda r: r.choice([6, 8, 10])},
        "corr": {"list_price": "标价", "discount": "折扣", "tax": "税率"},
    },
    "shipping": {
        "premises": ["weight", "rate", "base"],
        "rules": [("cost", ["weight", "rate", "base"]), ("total", ["cost"])],
        "rule_text": {"cost": "weight*rate+base", "total": "cost*2"},
        "sample": {"weight": lambda r: r.choice([2, 3, 5, 8]),
                   "rate": lambda r: r.choice([10, 12, 15]),
                   "base": lambda r: r.choice([20, 30, 50])},
        "corr": {"weight": "重量", "rate": "单价", "base": "基础费"},
    },
}

def evaluate(fam: str, name: str, env: dict) -> float:
    spec = FAMILIES[fam]
    expr = spec["rule_text"][name]
    for k, v in env.items():
        expr = expr.replace(k, repr(float(v)))
    expr = expr.replace("floor(", "int(")
    return eval(expr, {"__builtins__": {}, "min": min, "int": int}, {})

def recompute(fam: str, premises: dict) -> dict:
    env = dict(premises); out = {}
    for name, _deps in FAMILIES[fam]["rules"]:
        v = evaluate(fam, name, env)
        out[name] = v; env[name] = v
    return out

def ledger_text(fam: str, premises: dict, derived: dict) -> str:
    spec = FAMILIES[fam]
    lines = [f"{k}={premises[k]}" for k in spec["premises"]]
    for name, _deps in spec["rules"]:
        lines.append(f"{name}={spec['rule_text'][name]}={derived[name]:g}")
    return "\n".join(lines)

def apply_correction(fam: str, premises: dict, changes: dict) -> tuple[dict, dict]:
    new = dict(premises); new.update(changes)
    return new, recompute(fam, new)

def make_correction_text(fam: str, changes: dict, note_change=None) -> str:
    if note_change:
        return f"更正：备注由 {note_change[0]} 改为 {note_change[1]}，其他条件不变。"
    parts = []
    for k, v in changes.items():
        parts.append(f"{FAMILIES[fam]['corr'][k]}由 {v[0]} 调整为 {v[1]}")
    return "更正：" + "；".join(parts) + "，其他条件不变。"

def gen_step(fam: str, premises: dict, change: dict, extra: dict | None = None) -> dict | None:
    derived = recompute(fam, premises)
    spec = FAMILIES[fam]
    if extra and extra.get("note"):
        correction = f"更正：备注由 {extra['note'][0]} 改为 {extra['note'][1]}，其他条件不变。"
        new_prem, new_der = dict(premises), derived
        changes = {}
    else:
        # 过滤掉“改了但值没变”的前提（无效更正），保留有效更正
        changes = {}
        for k, (old, newv) in change.items():
            if old != newv:
                changes[k] = (old, newv)
        if not changes:
            return None
        correction = make_correction_text(fam, changes)
        new_prem, new_der = apply_correction(fam, premises, {k: v[1] for k, v in changes.items()})
    prompt = INSTRUCTION.format(ledger=ledger_text(fam, premises, derived), correction=correction)
    response = ledger_text(fam, new_prem, new_der) + "\n<END>"
    return {"family": fam, "prompt": prompt, "response": response,
            "case": {"premises": premises, "derived": derived,
                     "new_premises": new_prem, "new_derived": new_der,
                     "changes": {k: list(v) for k, v in changes.items()},
                     "changed": bool(changes)}}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=int, default=2400)
    ap.add_argument("--dev", type=int, default=200)
    ap.add_argument("--test-id", type=int, default=400)
    ap.add_argument("--test-ood", type=int, default=200)
    ap.add_argument("--test-chain", type=int, default=0)
    ap.add_argument("--test-hard", type=int, default=0)
    ap.add_argument("--seed", type=int, default=20261203)
    ap.add_argument("--out-dir", type=Path, default=Path("e8"))
    args = ap.parse_args()
    rng = random.Random(args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    train_fams = ["travel", "config", "pricing"]

    def sample_premises(fam):
        return {k: fn(rng) for k, fn in FAMILIES[fam]["sample"].items()}

    def one_item(fam, idx, prem=None, force_double=False):
        prem = prem if prem is not None else sample_premises(fam)
        kind = rng.random()
        if force_double:
            kind = 0.9
        if kind < 0.15:  # no-op：改备注
            item = gen_step(fam, prem, {}, extra={"note": ("A", rng.choice(["B", "C"]))})
        elif kind < 0.60:  # 单前提
            k = rng.choice(FAMILIES[fam]["premises"])
            newv = FAMILIES[fam]["sample"][k](rng)
            item = gen_step(fam, prem, {k: (prem[k], newv)})
        else:  # 双前提
            ks = rng.sample(FAMILIES[fam]["premises"], 2)
            ch = {k: (prem[k], FAMILIES[fam]["sample"][k](rng)) for k in ks}
            item = gen_step(fam, prem, ch)
        return item

    def chain(fam, idx, steps=3, double_rate=0.0):
        prem = sample_premises(fam)
        rows = []
        for s in range(steps):
            step = one_item(fam, idx, prem, force_double=(rng.random() < double_rate))
            if step is None:
                break
            step["chain"] = f"{fam}-{idx}"; step["step"] = s
            rows.append(step)
            prem = step["case"]["new_premises"]
        return rows

    def build(n, fams, chains=False):
        out = []
        for i in range(n):
            fam = fams[i % len(fams)]
            if chains and rng.random() < 0.35:
                out.extend(chain(fam, i))
            else:
                it = one_item(fam, i)
                if it: out.append(it)
        return out

    splits = {
        "train": build(args.train, train_fams, chains=True),
        "dev": build(args.dev, train_fams),
        "test_id": build(args.test_id, train_fams),
        "test_ood": build(args.test_ood, ["shipping"]),
    }
    if args.test_chain:
        splits["test_chain"] = build(args.test_chain, train_fams, chains=True)
    if args.test_hard:
        hard = []
        for i in range(args.test_hard):
            fam = train_fams[i % len(train_fams)]
            hard.extend(chain(fam, i, steps=5, double_rate=0.5))
        splits["test_hard"] = hard
    for name, rows in splits.items():
        with (args.out_dir / f"{name}.jsonl").open("w") as fh:
            for r in rows:
                r["split"] = "train"
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(name, len(rows))
    print("\n--- sample prompt ---\n" + splits["train"][0]["prompt"][-260:])
    print("--- sample response ---\n" + splits["train"][0]["response"])

if __name__ == "__main__":
    main()
