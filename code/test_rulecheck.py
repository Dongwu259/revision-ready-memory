#!/usr/bin/env python3
"""Gold regression tests for the corrected min/max rule parser."""
from e2_rulecheck import eval_rule

E = {"actual_price": 520.0, "cap": 450.0, "days": 4.0, "other": 2500.0, "budget": 7000.0}
assert eval_rule("min(actual_price, cap) * days", E) == 1800.0
assert eval_rule("max(actual_price, cap) * days", E) == 2080.0
assert eval_rule("min(actual_price, cap)", {"actual_price": 100.0, "cap": 300.0}) == 100.0
assert eval_rule("max(actual_price, cap)", {"actual_price": 300.0, "cap": 100.0}) == 300.0
assert eval_rule("min(520, 450) * 4", E) == 1800.0
assert eval_rule("max(520, 450) * 4", E) == 2080.0
print("rule parser gold tests: PASS")
