# Exp 12 results: raw bindings with a corrected-template guide (raw_guide2)

Protocol: PREREGISTRATION_T.md (hash file PREREGISTRATION_T.sha256). Analysis: analyze_t.py, output analyze_t_out.txt.
210 of 210 runs, $8.31. Graded with exp5_agents/grade_e.py (grade_t_out.txt, graded_e.json).

Families 1 to 5, both models pooled:
- raw_guide2 181/192 vs g4spec 182/192 (Exp 9): Fisher p = 1; tasks ahead 3, behind 3, tied 26; Wilcoxon p = 1; mean
  per-task difference -0.01 [-0.05, +0.04].
- raw_guide2 181/192 vs raw_guide 149/192 (Exp 10): Fisher p = 3e-6; ahead 13, behind 1, tied 18; Wilcoxon p = 0.0014;
  mean per-task difference +0.17 [+0.08, +0.26].
- Share of the raw_guide-to-g4spec gap closed: 0.97.
Secondary: range families F1-F2 69/78 (g4spec 69, raw_guide 37). gpt-oss-120b 86/96, Qwen 95/96. Median 3 turns, no run
used all 50. Family 6: 16/18.
Registered reading applied: on these tasks the interface of g4spec adds little beyond documentation with a sound template.

Deviations: the runner was stopped twice by the host's low-memory guard (after 4 and after 81 runs) and relaunched with
two workers and then one instead of the registered three. The five runs cut off partway were set aside
(main_t_aborted_memreap/, main_t_aborted_memreap2/, both in the transcript archive) and repeated. The template
correction was written after the misses of raw_guide on these tasks had been seen.
