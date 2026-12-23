#!/usr/bin/env python3
"""检查 ledger 里的规则表达式是否「可求值且与值一致」。

支持的语法很小：数字、字段名、+、*、括号、min(a,b)、max(a,b)。max 是对旧版只支持 min 的修正。

用法：
  python3 e2_rulecheck.py e2s/pred_1.7b_heldout.jsonl
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

TOKEN = re.compile(r"\s*(min|max|[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?|[()+*,])")


def tokenize(s: str) -> list[str]:
    out, i = [], 0
    s = s.replace("×", "*").replace("（", "(").replace("）", ")")
    while i < len(s):
        m = TOKEN.match(s, i)
        if not m:
            raise ValueError(f"bad token at {i}: {s[i:i+8]!r}")
        out.append(m.group(1))
        i = m.end()
    return out


class P:
    def __init__(self, toks, env):
        self.t, self.i, self.env = toks, 0, env

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def eat(self, x=None):
        tok = self.peek()
        if tok is None or (x is not None and tok != x):
            raise ValueError(f"expected {x}, got {tok}")
        self.i += 1
        return tok

    def expr(self):
        v = self.term()
        while self.peek() == "+":
            self.eat("+")
            v += self.term()
        return v

    def term(self):
        v = self.atom()
        while self.peek() == "*":
            self.eat("*")
            v *= self.atom()
        return v

    def atom(self):
        tok = self.peek()
        if tok == "(":
            self.eat("(")
            v = self.expr()
            self.eat(")")
            return v
        if tok in ("min", "max"):
            op = tok
            self.eat(op)
            self.eat("(")
            a = self.expr()
            self.eat(",")
            b = self.expr()
            self.eat(")")
            return min(a, b) if op == "min" else max(a, b)
        if tok is None:
            raise ValueError("unexpected end")
        self.eat()
        try:
            return float(tok)
        except ValueError:
            if tok not in self.env:
                raise ValueError(f"unknown field {tok}")
            return float(self.env[tok])


FIELDS = ["actual_price", "cap", "days", "other", "budget",
          "lodging_rule", "lodging", "total_rule", "total"]


def eval_rule(rule: str, env: dict) -> float:
    p = P(tokenize(rule), env)
    v = p.expr()
    if p.peek() is not None:
        raise ValueError(f"trailing tokens: {p.t[p.i:]}")
    return v


def check(values: list[str]) -> tuple[bool, bool]:
    """返回 (lodging 规则正确, total 规则正确)。"""
    vals = (values + [""] * 9)[:9]
    env = {}
    for i, f in enumerate(FIELDS[:5]):
        try:
            env[f] = float(vals[i])
        except ValueError:
            return False, False
    ok1 = ok2 = False
    try:
        ok1 = abs(eval_rule(vals[5], dict(env)) - float(vals[6])) < 1e-6
    except Exception:
        pass
    try:
        env2 = dict(env, lodging=float(vals[6]))
        ok2 = abs(eval_rule(vals[7], env2) - float(vals[8])) < 1e-6
    except Exception:
        pass
    return ok1, ok2


def main() -> None:
    for path in sys.argv[1:]:
        rows = [json.loads(l) for l in Path(path).open(encoding="utf-8")]
        n = len(rows)
        full = cover = val = r1 = r2 = both = 0
        for r in rows:
            vals = (r["values"] + [""] * 9)[:9]
            full += all(v.strip() for v in vals)
            cover += all(vals[i].strip() for i in range(5))
            gold = r["gold_values"]
            try:
                val += (float(vals[6]) == float(gold[6]) and float(vals[8]) == float(gold[8]))
            except ValueError:
                pass
            a, b = check(vals)
            r1 += a
            r2 += b
            both += a and b
        print(f"{path}: n={n} complete={100*full/n:.0f} coverage={100*cover/n:.0f} "
              f"values={100*val/n:.0f} rule_lodging={100*r1/n:.0f} rule_total={100*r2/n:.0f} "
              f"rule_both={100*both/n:.0f}")


if __name__ == "__main__":
    main()
