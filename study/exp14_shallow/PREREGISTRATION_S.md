# Exp 14: do shallow overlaps change simulated results? (pre-registration)

Written 2026-12-15 before any Exp 14 run (a 4-run timing check of the unmodified examples was made first; its output
was discarded and fixes nothing below). Frozen by PREREGISTRATION_S.sha256.

## Question
g4spec flags overlaps of 1 to 100 um that Geant4's sampling check can miss. Does a geometry with such an overlap,
simulated anyway, give results that differ from the corrected geometry, or emit navigation problems?

## Cases (run_shallow.py builds each spec; all mistakes pass `allow_overlaps=True`, Geant4's native check off)
Depths d = 1 um, 10 um, 100 um. For each case: one corrected geometry (`correct`), one repeat of it with another seed
(`null`), and one mistake per depth.
- A1 sampling_calorimeter: every scintillator layer moved by d toward its lead plate (flat sibling overlap, 50 per
  run). Corrected: the example. 2000 events per arm.
- A2 crystal_calorimeter: crystal pitch 2.2 cm - d (40 crystal-crystal overlaps). Corrected: pitch 2.2 cm (touching).
  1000 events per arm.
- A3 shielded_scintillator: crystal radius 4 cm + d inside a can of radius 4 cm (curved protrusion from the mother).
  Corrected: crystal radius 4 cm. 100000 events per arm.
- A4 silicon_telescope: each sensor moved by d into its kapton backing (thin sibling overlap, 6 per run). Corrected:
  the example. 5000 events per arm.
- B1 sphere_sphere and B2 sphere_in_hole of the curved set (the shapes for which Geant4 at 10000 points missed the
  20 shallow overlaps): sphere radii as in record 000 of each base (R1 43.977564 mm, R2 29.2105091 mm; ring rmin
  23.997332 mm, ball radius rmin/2), separation set for overlap d. Corrected: gap of 1 um. Both volumes sensitive.
  Source: 1 GeV e- along +x through the contact point, beam spot sigma 1 mm. 2000 events per arm.
Seeds: correct 100+k, null 200+k, mistake 300+10k+j (k case index, j depth index).

## Outcomes
Primary: per case and depth, shift of the mean total energy deposit in sensitive volumes, mistake vs correct, in
percent with its standard error, and Welch z. Secondary: the same for each sensitive volume in B; resolution (16-84
percentile half-width over median); photopeak fraction (A3); Geant4 exception warnings and errors, stuck-track
messages, and whether the run completed, from g4.log; and the null arm vs correct as a check of the noise.

## Reading (fixed now)
- A shift is measurable when |z| >= 3.2 (Bonferroni for 18 mistake comparisons at 0.05, two-sided).
- A navigation problem is any Geant4 exception or stuck-track message in a mistake run that is absent from both the
  correct and null runs of its case, or a run that does not complete.
- If no 1 um or 10 um mistake shows a measurable shift or a navigation problem, the paper states that overlaps of
  10 um or less did not change these results at the reached precision, gives that precision, and does not claim the
  shallow findings matter for physics results. 100 um is reported the same way.
- If any does, the paper reports which, by how much, and with the precision.
- If a null arm itself gives |z| >= 3.2, the noise estimate for that case is in doubt and that is reported.
The expected geometric size of each shift (material displaced over material traversed) is reported alongside but is
not a test.

## Part C, published geometries (conditional)
If each can be corrected by a scripted, reviewable edit and 10000 primaries run in under 2 CPU hours: LArIAT (1677
wire-end overlaps; corrected by shortening each flagged wire by its depth plus 1 um) and MOLLER (one 10 um overlap;
corrected by moving the downstream section 11 um). Muons (LArIAT) and 11 GeV electrons along the beam line (MOLLER);
outcomes as above, energy in the TPC active volume (LArIAT) and in the two pipe sections (MOLLER). If the condition
fails, Part C is reported as not done, with the reason.

## Limits fixed now
CPU only, one worker at below-normal priority. No paper edits until findings are reported.
