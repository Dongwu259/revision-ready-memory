#!/usr/bin/env python3
"""E12：自然 trace 小规模验证（GSM8K 解题步骤）。

把解题步骤里的算式链变成台账（v1=..., v2=...），更正题目里的一个数字后重算；
对比「原始解题文本」与「台账」两种记忆在更正后的准确率。
"""
from __future__ import annotations
import argparse, json, re
from pathlib import Path

ANN = re.compile(r"<<([^<>]+?)=([^<>]+?)>>")
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")

def norm_num(s: str) -> float:
    t = s.replace(",", "").replace("$", "").strip()
    try:
        return float(t)
    except ValueError:
        return float(eval(t, {"__builtins__": {}}, {}))

def fmt(x: float) -> str:
    return str(int(x)) if abs(x - round(x)) < 1e-9 else f"{x:g}"

def token_replace(expr: str, old: str, new: str) -> str:
    return re.sub(rf"(?<![\d.]){re.escape(old)}(?![\d.])", new, expr)

def eval_expr(expr: str):
    try:
        return eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None

def build_ledger(anns):
    """anns: [(expr, value)] -> (ledger_lines, ok, final_value)"""
    prev = []  # (name, value)
    lines = []
    for i, (expr, val) in enumerate(anns, 1):
        e = expr.replace(",", "").replace("$", "").strip()
        # 把先前结果替换成变量名（长的先换，避免 9 命中 90）
        for name, v in sorted(prev, key=lambda x: -abs(x[1])):
            tok = fmt(v) if abs(v - round(v)) < 1e-9 else f"{v:g}"
            if tok and re.search(rf"(?<![\d.]){re.escape(tok)}(?![\d.])", e):
                e = token_replace(e, tok, name)
        v = eval_expr(e)
        if v is None or abs(v - val) > 1e-6:
            # 名字替换可能破坏了原意；回退到原式（仍可解析）
            e = expr.replace(",", "").replace("$", "").strip()
            v = eval_expr(e)
            if v is None:
                return None, False, None
        name = f"v{i}"
        lines.append(f"{name}={e}={fmt(val)}")
        prev.append((name, val))
    return lines, True, prev[-1][1] if prev else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=Path("e12/gsm8k_test.jsonl"))
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--out", type=Path, default=Path("e12/test.jsonl"))
    args = ap.parse_args()
    rows = [json.loads(l) for l in args.source.open(encoding="utf-8")]
    out = []
    for r in rows:
        if len(out) >= args.n:
            break
        ans = r["answer"]
        anns = [(m.group(1), norm_num(m.group(2))) for m in ANN.finditer(ans)]
        if len(anns) < 2:
            continue
        m_final = re.search(r"####\s*(-?[\d,\.]+)", ans)
        if not m_final:
            continue
        final = norm_num(m_final.group(1))
        lines, ok, chain_final = build_ledger(anns)
        if not ok or abs(chain_final - final) > 1e-6:
            continue
        # 选一个题目里的数字，且出现在第一个算式里
        first_expr = anns[0][0].replace(",", "")
        cand = [n for n in NUM.findall(r["question"]) if n not in ("0", "1") and n in first_expr]
        if not cand:
            continue
        old = cand[0]
        new = str(int(float(old.replace(",", ""))) + 3)
        # 用替换后的算式重算整条链
        prev = []
        gold = None
        for i, (expr, val) in enumerate(anns, 1):
            e = expr.replace(",", "").replace("$", "").strip()
            for name, v in sorted(prev, key=lambda x: -abs(x[1])):
                tok = fmt(v) if abs(v - round(v)) < 1e-9 else f"{v:g}"
                if tok and re.search(rf"(?<![\d.]){re.escape(tok)}(?![\d.])", e):
                    e = token_replace(e, tok, name)
            e = token_replace(e, old, new)
            v = eval_expr(e)
            if v is None:
                gold = None; break
            prev.append((f"v{i}", v)); gold = v
        if gold is None or abs(gold - final) < 1e-6:
            continue
        raw = re.sub(r"<<[^<>]*>>", "", ans.split("####")[0]).strip()
        out.append({"id": len(out), "question": r["question"], "raw": raw,
                    "ledger": "\n".join(lines),
                    "correction": f"题目里的 {old} 改为 {new}。",
                    "gold": fmt(gold), "original": fmt(final)})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for x in out: fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    print("wrote", len(out))
    if out:
        print(out[0]["ledger"]); print(out[0]["correction"], "gold", out[0]["gold"])

if __name__ == "__main__":
    main()
