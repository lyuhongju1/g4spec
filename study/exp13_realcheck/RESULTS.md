# Exp 13 results (2026-12-15). CPU only, no API spend. Paper text not changed.

## Option 4: did raw-binding agents turn on Geant4's overlap check?
Script count_overlap_checks.py, output overlap_check_counts.txt/.json. "Asked" = code passes True as pSurfChk (8th arg,
or 7th in the G4Transform3D form) or calls CheckOverlaps or /geometry/test/run. "Ran" = Geant4's "Checking overlaps for
volume" seen in tool output (lower bound, agents often filtered output).
- Open-weight models without a guide asked in 23 of 268 raw runs (gpt-oss 2/105, Qwen 21/163).
- Claude: Haiku 161/171, Opus 44/171, Sonnet 13/171.
- Both guide arms: 420/420, because the guide's template passes True.
- Overlap warnings seen in any raw run: 16, of which 4 by Opus on the contradictory tasks.

## Option 1: published detector geometries
Files fixed by rule before checking (PLAN.md, data/sources.json with commits and SHA-256). Geant4's GDML reader builds
the tree; g4spec's unchanged checks run on it (g4spec_on_gdml.py; importer agrees with native g4spec on 200/200 specs
from exp1, test_import.py). Geant4 CheckOverlaps at 1000 and 10000 points, every finding printed (g4_on_gdml.py).
Placements renamed uniquely within each mother so both sides match placement by placement. Disputed findings
adjudicated by Geant4 at 1,000,000 points (adjudicate.py, score_adjudication.py, out/adjudicated.json).

Coverage (placements g4spec can judge, overlap / containment): SBND 3063/3303 and 2780; MicroBooNE 3863/3945 and 293;
LArIAT 778/800 and 774; DUNE FD 3111/3714 and 3111. Skipped solids are mostly Boolean (subtraction, union).

Findings within g4spec's scope, all confirmed at 1e6 points (no false positive by any run):
| file | confirmed | g4spec default | g4spec no limits | G4 1000 | G4 10000 |
| SBND v02_06 | 54 | 54 | 54 | 50 | 54 |
| MicroBooNE v12 | 32 | 32 | 32 | 32 | 32 |
| LArIAT | 1677 | 1021 (2 truncation warnings) | 1677 | 780 | 1122 |
| DUNE FD 10kt v1 | 0 | 0 | 0 | 0 | 0 |
| Geant4 G01 matricesandloops | 21 | 21 | 21 | 1 | 16 |
- Every LArIAT miss on either side is a wire end reaching into the G10 frame side (volTPCWPlaneLengthSide/WidthSide) of its plane, by 38 to 65 um in the
  geometry (G4spec reports lower bounds; the 1 to 100 um label is a histogram bin). g4spec's default
  misses come with its OVERLAP_CHECK_TRUNCATED warning; Geant4 gives no sign of the 555 it misses at 10000 points.
- In matricesandloops Geant4 at 10000 points misses 5 overlaps of rotated boxes 1 to 14 mm deep (corner contacts);
  g4spec's exact box test finds them.
- In SBND, Geant4 at 1000 points misses 4 findings 1 to 10 mm deep; at 10000 it finds all.
- Real problems in the released default geometries, checked by hand where noted: SBND CPA TPB foil 23 mm outside the
  active volume (hand-checked: z half 586 at 1942 vs active half 2505), CPA mesh 13.5 mm (hand-checked), CRT modules
  overlapping by 16 mm, building walls by 76 mm, wire planes 1.6 mm outside their TPC, CRT strips 0.5 to 2 mm outside
  their arrays; MicroBooNE PMT lens inside the PMT underside (63.5 mm), PMT and paddle 22 mm, CRT strips 2 to 10 mm.
  Geant4's check also finds these when run, so "unnoticed" cannot be claimed from the files alone.
- Out of g4spec's scope, Geant4 at 10000 points reports a further 1652 findings in SBND, 21 in MicroBooNE and 7 in
  LArIAT, all involving Boolean or other unsupported solids.

## Follow-ups (2026-12-15, PLAN.md amendment 1)
History (history/, persistence.json). The checked files are the newest releases.
- SBND: TPB foil, CPA mesh and wire planes outside their mothers first appear in v02_05 (added 2025-07-18), remain in
  v02_06 (added 2025-10-28, current default). CRT module overlap since v02_03 (2025-01-17), building walls since v02_00
  (2021). Issue/PR search found no report of these; SBND PRs show the Geant4 overlap check is used in development
  (PR 540: "the G4 overlap issue is gone").
- MicroBooNE: lens and underside coincide in v9, v10, v11, v12 (v12 last changed 2026-02-24). CRT strip overlaps 1024 in
  v11, 27 in v12. No overlap reports in the ubcore tracker.
Outside LArSoft (data2/, sources.json):
- MOLLER remoll geometry/mollerMother.gdml (inch unit defined as remoll does): 2496 placements, judged 981 / 265. One
  in-scope problem (10 um overlap of two downstream beam-pipe sections), found by all four runs. Geant4 reports 35 more
  out of scope.
- LDMX ldmx-det-v15-8gev (most-named in configs; shared_gdml_files placed as the build does): 7840 placements, judged
  6606 / 518. Clean in scope. Geant4 reports 1 out of scope: the ECal support box (tessellated) 10.16 cm outside
  em_calorimeters.
Totals over six detector files: 22098 placements, judged 18402 / 7741; out-of-scope Geant4 findings at 10000 points 1716.
Paper section updated in main.tex and main_phrasly.tex.
