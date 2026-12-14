# Exp 10 results (raw_guide arm), recorded 2026-12-12

Ran 2026-12-12 19:22 to 23:49 EST, 210/210 runs, $13.56, no harness errors, no repeats needed. All frozen hashes in
PREREGISTRATION_G.sha256 verify after the block. Outputs are grade_g_out.txt, graded_e.json and analyze_g_out.txt.

Primary (families 1 to 5, two models pooled):
- raw_guide 149/192, raw (Exp 9) 42/192, g4spec (Exp 9) 182/192.
- raw_guide vs raw: Fisher p 9.3e-29. Ahead on 30 of 32 tasks, 2 ties. Wilcoxon p 1.4e-6. Per-task gain +0.56 [0.46, 0.65].
- g4spec vs raw_guide: Fisher p 1.1e-6. g4spec ahead on 13, behind on 1, tied on 18. Wilcoxon p 0.0017. +0.17 [0.08, 0.28].
- Share of the gap closed by the guide: 0.76.

Secondary:
- Per model: gpt-oss-120b 63/96 (median 3 turns), qwen3.6-27b 86/96 (median 6 turns, no 50-turn runs).
- Family 6: raw_guide 15/18, against raw 5/18 and g4spec 6/18.
- Every graded run on families 1 to 5 ran Geant4.

Misses: 43 on families 1 to 5, 42 wrong plus 1 false alarm.
- 41 of them on the range families F1 and F2; 39 of those fall short of the key.
- Cause, shown by rerunning gpt-oss f1_ag_200mev r0, which reproduced its answer of 1.16 cm against a key of 4.11 cm:
  the template credits each step's deposit to the step midpoint. With depth bins (0.5 mm) much finer than the transport
  steps of a pencil beam, the profile becomes a comb of spikes, and the peak search locked onto a spike at 1.15 cm.
- Wrong range runs used much finer bins, relative to the range, than correct ones. This was checked roughly by regex,
  with mixed units, so no ratio is quoted.
