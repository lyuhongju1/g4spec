# Exp 14 control: does the calorimeter shift come from the overlap or from the material layout? (exploratory)

Written 2026-12-17 before any run. Not part of PREREGISTRATION_S.md. Follows followup_hi (exploratory, 50 000 events).

Question: in followup_hi the sampling calorimeter with every scintillator layer moved by d toward its lead plate gave
-0.97 +- 0.05 % at d = 10 um and -4.80 +- 0.05 % at d = 100 um. Moving a layer creates an overlap of depth d with the
lead and a gap of d behind the layer. Inside the overlap Geant4's navigator places a particle in one of the two volumes.
Two legal geometries reproduce the two possible readings with no overlap:
- leadwins: scintillator spans [2, 6-d] mm in each cell (thickness 4-d), lead unchanged, gap d behind.
- scintwins: lead spans [0, 2-d] mm (thickness 2-d), scintillator [2-d, 6-d] (thickness 4), gap d behind.
If the overlap result matches one control within errors, the shift is the physics of that material layout. If it
matches neither, the overlap itself changes transport.

Design: G4spec example sampling_calorimeter, 50 000 events per arm, FTFP_BERT, new seeds:
correct 600; d10_overlap 601, d10_leadwins 602, d10_scintwins 603; d100_overlap 604, d100_leadwins 605,
d100_scintwins 606. Overlap arms run with allow_overlaps and Geant4's native check off, as in followup_hi. G4spec 0.1.2.
Outcome: mean edep_total_MeV, relative shift of each arm against correct, z from standard errors, and the difference
overlap minus each control with its z. Reading: agreement when |z| < 3.2 (the registered threshold of Exp 14).
Whatever the outcome, it is reported.
