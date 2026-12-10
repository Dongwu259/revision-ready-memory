#!/usr/bin/env python3
"""E14：集合不唯一时，让 flash 在候选里选；测 identity。"""
from __future__ import annotations
import argparse, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for cand in (ROOT / "explore",):
    if cand.exists(): sys.path.insert(0, str(cand))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from e3d_grammar import cands, ev  # noqa: E402

NUM = re.compile(r"\d+")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("e14/items.jsonl"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", type=Path, default=Path("e14/select.jsonl"))
    args = ap.parse_args()
    from openai import OpenAI
    from run_interrupt import load_key
    client = OpenAI(api_key=load_key(), base_url="https://api.deepseek.com")
    rows = [json.loads(l) for l in args.items.open(encoding="utf-8")]
    jobs = []
    for r in rows:
        obs = r["obs"]
        first = obs[0]
        cs = cands(first["actual_price"], first["cap"], first["days"])
        keep = [n for n, _ in cs
                if all(abs(ev(n, o["actual_price"], o["cap"], o["days"]) - o["value"]) < 1e-6 for o in obs)]
        if len(keep) == 2:
            jobs.append((r, keep))

    def ask(r, keep):
        lines = "\n".join(f"实际价 {o['actual_price']}，上限 {o['cap']}，{o['days']} 天，住宿 {o['value']:g}"
                          for o in r["obs"])
        prompt = (f"有一条报销规则，但没写下来。观测到：\n{lines}\n\n"
                  f"候选规则：\nA. {keep[0]}\nB. {keep[1]}\n\n哪条规则与所有观测一致？只输出 A 或 B。")
        resp = client.chat.completions.create(model="deepseek-flash",
            messages=[{"role":"user","content":prompt}], temperature=0.0,
            max_tokens=8, extra_body={"thinking":{"type":"disabled"}})
        ans = (resp.choices[0].message.content or "").strip()
        idx = 0 if ans.upper().startswith("A") else 1 if ans.upper().startswith("B") else -1
        picked = keep[idx] if idx >= 0 else None
        return {"id": r["id"], "true": r["rule"], "keep": keep, "picked": picked,
                "ok": picked == r["rule"]}

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        out = list(ex.map(lambda x: ask(*x), jobs))
    with args.out.open("w") as fh:
        for r in out: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    ok = sum(r["ok"] for r in out)
    print(f"n={len(out)} selector_identity={100*ok/max(1,len(out)):.0f}% "
          f"(chance 50)")

if __name__ == "__main__":
    main()
