#!/usr/bin/env python3
"""跑 F1：三种笔记（cmp / ctl / ctl_pad）× 两个 reader（flash / Qwen3-4B）。

协议（与 §23 的干净 T7 相同）：记忆 → 更正 → 追问，只给三个数字。
计分：hotel / per / total 分别对错，all3，以及 stale（答案里出现被更正的旧值）。

用法：
  python3 f1_run.py --backend api   --conditions cmp,ctl,ctl_pad --out runs/f1_flash.jsonl
  python3 f1_run.py --backend local --model /path/Qwen3-4B --conditions cmp,ctl,ctl_pad \
      --out runs/f1_4b.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore", ROOT / "code" / "eval", ROOT / "eval", ROOT.parent / "code" / "eval"):
    if cand.exists():
        sys.path.insert(0, str(cand))

SYS = "你是一个严谨的助手。严格按照每轮要求的格式回答，不要展开，不要解释。"
NUM = re.compile(r"-?\d[\d,]*")


def nums(text: str) -> list[int]:
    out = []
    for m in NUM.findall(text or ""):
        try:
            out.append(int(m.replace(",", "")))
        except ValueError:
            pass
    return out


def messages(item: dict, note: str) -> list[dict]:
    return [
        {"role": "system", "content": SYS},
        {"role": "user", "content": "（上一轮：你已阅读制度并完成推导。）"},
        {"role": "assistant", "content": note + "\n已记住"},
        {"role": "user", "content": item["correction"]},
    ]


def score_row(item: dict, answer: str, field: str = "all") -> dict:
    got = nums(answer)
    if field == "hotel":
        ok = item["expect_hotel"][0] in got
        stale = (not ok) and any(v in got for v in item["stale_values"])
        return {"hotel_ok": ok, "per_ok": None, "total_ok": None, "all_ok": ok,
                "stale": stale, "answer": answer}
    want = item["expect"]
    fields = {k: want[i] in got for i, k in enumerate(("hotel", "per", "total"))}
    stale = (not all(fields.values())) and any(v in got for v in item["stale_values"])
    return {"hotel_ok": fields["hotel"], "per_ok": fields["per"], "total_ok": fields["total"],
            "all_ok": all(fields.values()), "stale": stale, "answer": answer}


def probe_of(item: dict, field: str) -> str:
    return item["probe_hotel"] if field == "hotel" else item["probe"]


def run_api(items: list[dict], conds: list[str], workers: int, field: str) -> list[dict]:
    from openai import OpenAI
    from run_interrupt import load_key
    client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")

    def one(item: dict, cond: str) -> dict:
        msgs = messages(item, item["notes"][cond])
        r = client.chat.completions.create(model="deepseek-flash", messages=msgs, temperature=0.0,
                                           max_tokens=160, extra_body={"thinking": {"type": "disabled"}})
        ack = (r.choices[0].message.content or "").strip()
        msgs.append({"role": "assistant", "content": ack})
        msgs.append({"role": "user", "content": probe_of(item, field)})
        r2 = client.chat.completions.create(model="deepseek-flash", messages=msgs, temperature=0.0,
                                            max_tokens=160, extra_body={"thinking": {"type": "disabled"}})
        ans = (r2.choices[0].message.content or "").strip()
        row = {"item_id": item["id"], "condition": cond, "switch": item["switch"],
               "template": item["template"], "kind": item["kind"], "backend": "flash"}
        row.update(score_row(item, ans, field))
        return row

    rows = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(one, it, c) for it in items for c in conds]
        for i, f in enumerate(futs, 1):
            rows.append(f.result())
            if i % 25 == 0:
                print(f"{i}/{len(futs)}", flush=True)
    return rows


def run_local(items: list[dict], conds: list[str], model: str, bs: int, field: str) -> list[dict]:
    from lp_local import LocalLM  # noqa: E402

    lm = LocalLM(model)
    rows = []
    for cond in conds:
        msgs = [messages(it, it["notes"][cond]) for it in items]
        acks = lm.chat_batch(msgs, 96, bs)
        for i, ack in enumerate(acks):
            msgs[i].append({"role": "assistant", "content": ack})
            msgs[i].append({"role": "user", "content": probe_of(items[i], field)})
        answers = lm.chat_batch(msgs, 96, bs)
        for it, ans in zip(items, answers):
            row = {"item_id": it["id"], "condition": cond, "switch": it["switch"],
                   "template": it["template"], "kind": it["kind"], "backend": "local"}
            row.update(score_row(it, ans, field))
            rows.append(row)
        print(f"{cond} done", flush=True)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("f1_items.jsonl"))
    ap.add_argument("--backend", choices=["api", "local"], default="api")
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--conditions", default="cmp,ctl,ctl_pad")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--bs", type=int, default=12)
    ap.add_argument("--field", choices=["all", "hotel"], default="all",
                    help="all=问三个数（含加法）；hotel=只问变更字段（F1′）")
    ap.add_argument("--out", type=Path, default=Path("runs/f1.jsonl"))
    args = ap.parse_args()

    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    conds = args.conditions.split(",")
    rows = (run_api(items, conds, args.workers, args.field) if args.backend == "api"
            else run_local(items, conds, args.model, args.bs, args.field))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    for cond in conds:
        rs = [r for r in rows if r["condition"] == cond]
        def pct(key):
            vals = [r[key] for r in rs if r[key] is not None]
            return 100.0 * sum(bool(v) for v in vals) / len(vals) if vals else float("nan")
        print(f"{cond:8s} n={len(rs):3d} all={pct('all_ok'):5.1f} hotel={pct('hotel_ok'):5.1f} "
              f"total={pct('total_ok'):5.1f} stale={pct('stale'):5.1f}")


if __name__ == "__main__":
    main()
