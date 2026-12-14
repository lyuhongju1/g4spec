# Exp 11 results (g4spec_nocheck arm), recorded 2026-12-13

Ran 2026-12-13 00:58 to 03:56 EST. 209/210 runs completed in the block, $11.18. Grading, re-validation and analysis
ran automatically (postprocess_n.log). All frozen hashes in PREREGISTRATION_N.sha256 verify.

Infrastructure repeat: qwen f2_ge_15mev r2 crashed the harness at turn 9. The harness printed a command containing
U+03BC to a cp1252 console (UnicodeEncodeError), so the failure came from the harness, not the agent. The attempt was
moved to failed_attempts/ and repeated once on 2026-12-13 with PYTHONIOENCODING=utf-8 set for that process only; the
harness code is unchanged. The repeat finished (answer 87.0 um, $0.17). The analysis was rerun on all 210 runs.

Primary (families 1 to 5, two models pooled):
- g4spec 182/192 vs nocheck 179/192: Fisher p 0.67. Tasks: g4spec ahead 4, behind 3, tied 25. Wilcoxon p 0.47.
  Per-task difference +0.02 [-0.02, +0.05].

Secondary:
- nocheck 179/192 vs raw_guide 149/192: Fisher p 1.9e-5. Wilcoxon p 0.004.
- Share of the g4spec lead over raw_guide lost without checks: 0.09.
- Per model: gpt-oss 83/96, qwen 96/96. Family 6: 4/18 (g4spec 6/18).

Re-validation:
- 465 executed specs in 192 runs. 22 runs executed at least one spec that fails the normal checks.
- Runs by error code: SOURCE_OUTSIDE_WORLD 17, VOLUME_OUTSIDE_PARENT 4, MATERIAL_UNKNOWN 2 (one run has two codes).
- All 17 source cases put the source exactly on the world surface (z = -10, -90 or -240 mm in worlds of +-10, +-90
  and +-240 mm). This follows the layout of Geant4's TestEm3 and B4 examples. The validator counts the surface as
  outside, while Geant4 transports such particles normally.
- 21 of the 22 runs answered correctly. In 19 of them the last full run still had the error.
- The one wrong run (gpt-oss f2_cesium_iodide_15mev r1) last simulated a spec that passes the checks.
