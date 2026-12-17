# Exp 1 addendum: Geant4's check at 10^5 and 10^6 points on the final curved-contact set (exploratory)

Written 2026-12-17 before the runs, after a reviewer asked for Geant4's sensitivity as a function of cost. Same 360
cases (final.jsonl, 144 overlapping, 216 clean) and the same g4check.py as the 1000- and 10 000-point runs; only the
resolution changes. Outcome: overlaps found, false alarms, and the time CheckOverlaps takes per case (check_s), next to
G4spec's validation time. Run while another CPU job was active, so times are upper bounds. Reported whatever the outcome.
