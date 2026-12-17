#!/usr/bin/env python3
"""E3q-menu with explicit candidate enumeration (CoT).

The original menu experiment asked flash to pick a question directly and got
84% end-to-end. Here the prompt asks the model to first compute what each
candidate would answer to each menu question, then pick a discriminating one.
This isolates whether the 84% is a capability limit or a prompting artifact.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "explore"))
from run_interrupt import load_key  # noqa: E402
from e2_rulecheck import eval_rule  # noqa: E402

NUM = re.compile(r"\d+")

PROBES = [
    {"id": 1, "kind": "premise", "premise": "below", "compare": "cap",
     "q": "如果实际价低于上限，住宿是否等于『上限×天数』？"},
    {"id": 2, "kind": "premise", "premise": "below", "compare": "actual",
     "q": "如果实际价低于上限，住宿是否等于『实际价×天数』？"},
    {"id": 3, "kind": "premise", "premise": "above", "compare": "cap",
     "q": "如果实际价高于上限，住宿是否等于『上限×天数』？"},
    {"id": 4, "kind": "premise", "premise": "above", "compare": "actual",
     "q": "如果实际价高于上限，住宿是否等于『实际价×天数』？"},
    {"id": 5, "kind": "min", "q": "住宿是否取实际价与上限的较小者？"},
]


def describe(rule: str) -> str:
    return "取实际价与上限的较小者" if "min" in rule.lower() else "总是按每晚上限"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e3s/test_amb.jsonl"))
    ap.add_argument("--pred", type=Path, default=Path("e3s/pred_amb.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("e3s/probe_menu_cot.jsonl"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--no-semantic", action="store_true")
    args = ap.parse_args()
    from openai import OpenAI
    client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")
    probes = [p for p in PROBES if not (args.no_semantic and p["kind"] == "min")]
    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]

    def one(it, pr):
        members = [m.strip() for m in (pr["values"][5] or "").split("|") if m.strip()]
        if len(members) != 2:
            return {"id": it["id"], "skipped": True}
        trace = it["prompt"].split("推导：\n", 1)[1].split("\n\n按下面字段", 1)[0]
        menu = "\n".join(f"{p['id']}. {p['q']}" for p in probes)
        prompt = (
            f"推导：\n{trace}\n\n对这条推导有两种可能的规则：\n"
            f"A. {describe(members[0])}\nB. {describe(members[1])}\n\n"
            f"问题菜单：\n{menu}\n\n"
            "请先分别算出 A 和 B 对每个问题的答案（是/否），再判断哪些问题能区分 A、B。"
            "最后单独一行输出：答案：编号。"
        )
        r = client.chat.completions.create(
            model="deepseek-flash", messages=[{"role": "user", "content": prompt}],
            temperature=0.0, max_tokens=900,
            extra_body={"thinking": {"type": "disabled"}})
        text = (r.choices[0].message.content or "").strip()
        nums = NUM.findall(text)
        pid = int(nums[-1]) if nums else 0
        probe = next((p for p in probes if p["id"] == pid), None)
        if probe is None:
            return {"id": it["id"], "skipped": True}
        hidden_rule = "min(actual_price,cap)*days" if it["hidden"] == "min" else "cap*days"
        case = it["case"]

        def ans(rule):
            a, c, d = float(case["actual"]), float(case["cap"]), float(case["days"])
            if probe["kind"] == "premise":
                a2 = c - 100 if probe["premise"] == "below" else c + 100
                want = (c if probe["compare"] == "cap" else a2) * d
                return "是" if abs(eval_rule(rule, {"actual_price": a2, "cap": c, "days": d}) - want) < 1e-6 else "否"
            return "是" if ("min" in rule.lower()) else "否"

        user_ans = ans(hidden_rule)
        exp_a, exp_b = ans(members[0]), ans(members[1])
        discriminative = exp_a != exp_b
        chosen = members[0] if user_ans == exp_a else members[1] if discriminative else members[0]
        env = {"actual_price": float(case["actual"]), "cap": float(case["cap_new"]), "days": float(case["days"])}
        try:
            v = eval_rule(chosen, env)
        except Exception:
            v = None
        return {"id": it["id"], "probe": pid, "discriminative": discriminative,
                "ok": v is not None and abs(v - case["lodging_after"]) < 1e-6,
                "hidden": it["hidden"], "raw_end": text[-220:]}

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        rows = list(ex.map(lambda x: one(*x), zip(items, preds)))
    with args.out.open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    done = [r for r in rows if not r.get("skipped")]
    disc = sum(r["discriminative"] for r in done)
    print(f"n={len(done)} discriminative_pick={100*disc/len(done):.0f}% "
          f"menu_acc={100*sum(r['ok'] for r in done)/len(done):.0f}%")


if __name__ == "__main__":
    main()
