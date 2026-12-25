# v1.0.4 corrections (2026-12-23)

- **Max parser.** `e2_rulecheck.py` previously supported only `min` function calls, so the held-out `max` gold signature failed. It now supports `min` and `max`; `test_rulecheck.py` adds gold regression tests. The held-out `max` identity is **106/200** at two probes (53.0%; parseable 150/200, 75.0%), not 0. The old 0% claim was an evaluator defect and is removed from the corrected paper.
- **Short-summary headline.** The paper's 57% revision figure was wrong for the released 200-item run. The raw run is 196/200 recall and 124/200 recomputation (98% / 62%); the full trace is 182/200, a 29-point gap. No model outputs were changed.
- **E3d/E4 joint counts.** The 392/132 joint count is impossible with 259 identified rules; it is removed. E3d has 400/400 day-change answers and 259/400 identity under a cap-changing execution; E4 has writer identity 374/400, revision 345/400, and oracle 400/400, 363/400.
- **E17 causal label claims.** The generator admits a 300/300 shortcut; the paper now reports descriptive format and direction effects and does not claim label necessity or an isolated role-binding mechanism.
- **E18.** Ten probes leave writer/selector identity at 374/400 and 259/400; the ambiguous-writer figure moves 88/300 → 82/300, not unchanged.
- **1.7B direction.** The average label contrast is +5.0 [−1.0, 11.3], but its direction cells have opposite signs; no model-size-threshold claim is made.
- **Deprecated v1.0.3 component claims.** The v1.0.3 README's 0% held-out `max`, 27% guessing baseline, 100% ambiguity result, 6% executable claim, and repair 68/18/0 matrix are not part of the corrected v4 paper. They remain in the repository/data for traceability and should not be cited as v4 results.


## 2026-12-24 second-review corrections (released in v1.0.5, 2026-12-25)

- **Percentage/count typo.** v1.0.4's README/CORRECTIONS wrote the `max` audit percentages as numerators (`53/200`, `75/200`). The correct counts are parseable **150/200 = 75.0%**, two-probe identity **106/200 = 53.0%**, ten-probe/literal **91/200 = 45.5%**. The v1.0.4 parser fix and predictions are unchanged; this is a documentation correction only.
- **LP frozen data added.** `data/lp/runs/` and `data/lp/summaries/` now contain the five-condition runs and summaries; `code/lp_recount.py` recomputes the headline, joint table and 78/22 split with assertions. The no-note arm is the `dropped` condition in `runs/full.jsonl`; the two summaries are distinguished by file, not by the `condition` field.
- **E12 status.** The GSM8K-derived E12 experiment is historical: the audit found incorrect references and an invalid rewrite. It is withdrawn from the current papers and is not a current result. Raw material remains for traceability.
- **E16 status.** The E16 C arm is not available; E16 is withdrawn from the current papers because its four-arm comparison cannot be traced.
- **Artifact publication.** v1.0.5 is the published correction release; v1.0.4 remains available for traceability.
