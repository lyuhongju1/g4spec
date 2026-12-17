# Exp 14 follow-up: sampling calorimeter at higher statistics (exploratory)

Written 2026-12-16 before any run. Not part of PREREGISTRATION_S.md; the registered result stands as reported.

Motivation: in the registered runs (2000 events per arm) the sampling calorimeter shifted by -0.09% (z -0.35) at 1 um,
-0.69% (z -2.80) at 10 um and -4.59% (z -18.6) at 100 um. The 10 um point is below the registered |z| >= 3.2 but has
the sign of the 100 um shift. This follow-up asks whether a shift exists at 1 and 10 um.

Design: the same builder as run_shallow.py case A1 (G4spec example sampling_calorimeter, scintillator moved by d
into the lead), 50 000 events per arm, arms correct, null (correct with another seed), d1um, d10um, d100um,
new seeds 500-504. Outcome: mean edep_total_MeV, relative shift against correct, z from the standard errors.
Reading: a shift is reported as measured if |z| >= 3.2 (the registered threshold); the null arm shows the scale of
seed noise. Whatever the outcome, it is reported.
