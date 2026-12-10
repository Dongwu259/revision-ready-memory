#!/usr/bin/env python3
"""E3d 文法选择：一致性过滤 + 反事实过滤（天数改后必须变），再由 flash 按 trace 选。"""
from __future__ import annotations
import argparse, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore", ROOT.parent / "eval", ROOT / "eval", ROOT / "code" / "eval"):
    if cand.exists():
        sys.path.insert(0, str(cand))

NUM = re.compile(r"-?\d[\d,]*")
FIELDS = ["actual_price", "cap", "days", "other", "budget",
          "lodging_rule", "lodging", "total_rule", "total"]

def f(x):
    try: return float(str(x).strip())
    except ValueError: return None

def cands(a, c, d):
    base = {"actual_price": a, "cap": c, "days": d}
    terms = dict(base)
    terms["min(actual_price,cap)"] = min(a, c)
    terms["max(actual_price,cap)"] = max(a, c)
    out = []
    for x in list(terms):
        out.append((f"{x}*days", terms[x] * terms["days"]))
        for y in ("actual_price", "cap"):
            if x != y:
                out.append((f"min({x},{y})", min(terms[x], terms[y])))
                out.append((f"max({x},{y})", max(terms[x], terms[y])))
    for x in ("min(actual_price,cap)", "max(actual_price,cap)"):
        out.append((f"{x}*days", terms[x] * terms["days"]))
    seen, uniq = set(), []
    for n, v in out:
        if n not in seen and v > 0:
            seen.add(n); uniq.append((n, v))
    return uniq

def ev(name, a, c, d):
    try:
        return float(eval(name, {"__builtins__": {}}, {"actual_price": a, "cap": c, "days": d, "min": min, "max": max}))
    except Exception:
        return None

def trace_of(prompt):
    return prompt.split("推导：\n", 1)[1].split("\n\n按下面字段", 1)[0]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e3d/test.jsonl"))
    ap.add_argument("--pred", type=Path, default=Path("e3d/pred_4b.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("e3d/grammar.jsonl"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--backend", choices=["api", "local"], default="api")
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--bs", type=int, default=16)
    args = ap.parse_args()
    client = None
    if args.backend == "api":
        from openai import OpenAI
        from run_interrupt import load_key
        client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")

    items = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    preds = [json.loads(l) for l in args.pred.open(encoding="utf-8")]
    rows = []
    for it, pr in zip(items, preds):
        v = (pr["values"] + [""] * 9)[:9]
        a, c, d = f(v[0]), f(v[1]), f(v[2]); lod = f(v[6])
        c_new_days = it["case"]["days_new"]
        if None in (a, c, d, lod):
            rows.append({"id": it["id"], "ok": False, "reason": "premise"}); continue
        keep = []
        for name, val in cands(a, c, d):
            if abs(val - lod) > 1e-6:
                continue
            after = ev(name, a, c, c_new_days)
            if after is None or abs(after - lod) < 1e-6:
                continue  # 反事实过滤：天数改动后必须变
            keep.append(name)
        rows.append({"id": it["id"], "cand": keep, "trace": trace_of(it["prompt"]),
                     "a": a, "c": c, "d": d, "d_new": c_new_days,
                     "lodging": lod, "after": it["case"]["lodging_after"], "rule": it["rule"]})

    def choose_prompt(r):
        opts = "\n".join(f"{i+1}. {n}" for i, n in enumerate(r["cand"]))
        return (f"推导：\n{r['trace']}\n\n已知 premises: actual_price={r['a']:g}, cap={r['c']:g}, days={r['d']:g}，"
                f"lodging={r['lodging']:g}。\n下面哪条规则与推导一致？只输出编号。\n{opts}")

    if args.backend == "local":
        from lp_local import LocalLM
        lm = LocalLM(args.model)
        idxs = [i for i, r in enumerate(rows) if r.get("cand")]
        prompts = [choose_prompt(rows[i]) for i in idxs]
        outs = lm.text_batch(prompts, 12, args.bs)
        for i, out in zip(idxs, outs):
            m = NUM.search(out or "")
            k = int(m.group()) - 1 if m else -1
            rows[i]["picked"] = rows[i]["cand"][k] if 0 <= k < len(rows[i]["cand"]) else None
        rows = list(rows)
    else:
        def choose(r):
            if not r.get("cand"):
                return r
            try:
                resp = client.chat.completions.create(
                    model="deepseek-flash", messages=[{"role": "user", "content": choose_prompt(r)}],
                    temperature=0.0, max_tokens=10, extra_body={"thinking": {"type": "disabled"}})
                m = NUM.search((resp.choices[0].message.content or "").strip())
                k = int(m.group()) - 1 if m else -1
                r["picked"] = r["cand"][k] if 0 <= k < len(r["cand"]) else None
            except Exception:
                r["picked"] = None
            return r

    if args.backend == "api":
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            rows = list(ex.map(choose, rows))

    ok = 0
    for r in rows:
        if r.get("picked"):
            got = ev(r["picked"], r["a"], r["c"], r["d_new"])
            r["transfer_ok"] = got is not None and abs(got - r["after"]) < 1e-6
            ok += r["transfer_ok"]
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"picked/transfer_ok {ok}/{len(rows)} = {100*ok/len(rows):.0f}%")
    for rule in sorted({r["rule"] for r in rows}):
        rs = [r for r in rows if r["rule"] == rule]
        print(f"  {rule:6s} n={len(rs)} transfer={100*sum(r.get('transfer_ok', False) for r in rs)/len(rs):.0f}%")

if __name__ == "__main__":
    main()
