# Exp 14 Part C results: published geometries (PREREGISTRATION_S.md, section "Part C")

Run 2026-12-16, 14:50 to 15:27, CPU only, one process at a time at below-normal priority, no API use. Both
geometries met the registered condition and were run. 6 of 6 runs completed.

## What was run
- Application: sim_gdml.py (geant4_pybind, Geant4 11.4.p01, the g4spec-work venv interpreter, `python -I`). The GDML
  file is read by Geant4's G4GDMLParser with its overlap check off, so the published geometry is simulated as it is.
  FTFP_BERT, default production cut (0.7 mm), serial run manager, no magnetic field. Energy deposit is scored by
  Geant4's G4PSEnergyDeposit on the scored logical volumes and summed per event. The inch unit is defined before
  reading, as remoll does and as in Exp 13.
- Arms per geometry, as in Parts A/B: `correct` (corrected geometry), `null` (corrected geometry, other seed),
  `published` (the file as released, the "mistake" arm). 10000 primaries each. Seeds continue Parts A/B with case
  index k = 6 (LArIAT) and 7 (MOLLER): correct 100+k, null 200+k, published 300+10k.
- LArIAT source (chosen before the runs, cosmic-like): mu-, kinetic energy 4 GeV, zenith angle drawn from
  dN/dcos(theta) proportional to cos^2(theta), uniform azimuth. A point is drawn uniformly in the box of volTPC (global
  x -8.0 to 491.7, y -250 to 250, z -50 to 950 mm) and the muon starts on the plane y = +1900 mm (air of the detector
  enclosure) on the line through that point. Outcome: energy deposited in volTPCActive.
- MOLLER source: e-, 11 GeV, along +z on the beam axis, starting at z = -6000 mm in the vacuum of the upstream target
  beam pipe (1.1 m upstream of the LH2 cell, which spans z = -5125 to -3875 mm). Outcome: energy deposited in the two
  overlapping sections, logicDriftpipe_end (Driftpipe_endphys) and DSpipeNeck_log (DSpipeNeck_phys), and their sum.
- Inputs: lariat.gdml from exp13_realcheck/data/lariat and the remoll geometry/ tree from exp13_realcheck/data2/moller,
  copied byte for byte into geom/*_published (SHA-256 of lariat.gdml 2dd00dcf...5b2e, identical to the source; the
  MOLLER copy is identical to the source tree by `diff -r`).

## Registered condition (scripted correction, 10000 primaries in under 2 CPU hours)
Short timing runs on the published files (timing/): LArIAT 200 muons in 5.8 s CPU, MOLLER 20 electrons in 8.4 s CPU
(about 0.06 s per event after the first). Projected 10000 primaries: a few minutes (LArIAT) and about 11 minutes
(MOLLER). Both under 2 CPU hours. Measured in the full runs: LArIAT 23 s CPU per arm, MOLLER 657 to 693 s CPU per arm.
Both geometries could be corrected by a scripted edit (below), so neither was "not done".

## Corrections applied
LArIAT (make_lariat_corrected.py, edit log verify/lariat_edits.json, output geom/lariat_corrected/lariat.gdml,
SHA-256 9e147f34...0cd3). Input: the 1677 g4spec findings of Exp 13 (out_nolimits, all confirmed by Geant4 at 1e6
points). 1670 of them involve wires, in 706 wires: 240 collection, 240 induction and 226 shield-plane wires (every wire
of the three planes). Every flagged wire was edited and nothing else.
- Wire ends (the registered correction): 480 induction and collection wires were shortened, 960 ends in all. The wires
  are tilted (60 degrees to the frame's x side) and their ends sit on the inner faces of the G10 frame, so the rim of
  each flat end reaches into the frame by r*sqrt(1-(a.n)^2): 64.95 um at the x sides, 37.5 um at the z sides (r = 75
  um). Each end was shortened along the wire until the rim clears the face by 1 um, that is by (depth + 1 um)/|a.n|.
  Deviation from the registered wording: "shortened by its depth plus 1 um" was applied with the exact depth (g4spec
  reports a lower bound, 33 to 49 um) and converted from the face normal to the wire axis; shortening by depth + 1 um
  along the wire would have left the overlaps in place. Trims ranged from 44.5 to 582 um per end. The largest belongs
  to one corner wire per plane (index 46, volTPCWireCommon), whose end reaches 290 um past the x side.
- Not foreseen by the registration: every wire of all three planes is centred on a face of its 4 mm plane (local y =
  +-2 mm), so half of each wire sticks out of its plane by 75 um, into the neighbouring plane or, for the shield plane,
  into volTPCActive (these are 706 of the 1677 findings and are not wire-end overlaps). These 706 wires were moved 76
  um toward their plane's centre. The first and last shield wires were also centred on the frame side parallel to them
  (75 um); they were moved 76 um away from it.
- Left as published in both arms: the 7 findings that do not involve wires (outer and inner ring pairs, 150 and 325
  um; punch-through paddles 5 to 350 mm).
- Check of the corrected file (verify/): g4spec with sampling limits lifted reports 7 findings (exactly the 7 non-wire
  ones; published 1677). Geant4 CheckOverlaps at 10000 points flags 19 placements (published 727), none involving a
  wire; the rest are the non-wire findings above and Boolean/extruded solids outside g4spec's scope.

MOLLER (make_moller_corrected.py, verify/moller_edits.json, geom/moller_corrected/geometry). One line of
hybrid/hybridDaughter_unified.gdml was changed (Driftpipeend_pos y = 0.01 mm to y = 0); the other 318 files are
identical to the published copy. The overlap is radial: DSpipeNeck (rmax 730.25 mm) and Driftpipe_end (rmin 730.25
mm) are coaxial by design and overlap along z by 25.4 mm, and the 0.01 mm offset in y pushes one 10 um into the other.
Deviation from the registered wording ("moved 11 um"): a shift along z cannot remove a radial overlap, and a shift of
11 um along -y would leave a 1 um overlap on the +y side, so the downstream section was moved 10 um (to coaxial,
touching). Check: g4spec reports 0 findings (published 1); Geant4 at 10000 points flags 52 placements (published 53)
and no longer reports the Driftpipe_end/DSpipeNeck pair. A 200 nm overlap of Driftpipe_end with the Driftpipe polycone
(outside g4spec's scope, not part of the registered correction) remains in both arms.

## Outcomes (mean energy deposit per primary, published vs corrected; measurable at |z| >= 3.2)
| Geometry | corrected mean | published mean | shift | z | precision (1 SE) |
|---|---|---|---|---|---|
| LArIAT, volTPCActive (10000 mu-) | 93.00 MeV | 93.88 MeV | +0.94% | +1.16 | 0.81% |
| MOLLER, sum of the two sections (10000 e-) | 0.0019 MeV | 0.0004 MeV | -81% | -1.33 | 61% |
| MOLLER, Driftpipe_end | same as the sum | | -81% | -1.33 | 61% |
| MOLLER, DSpipeNeck | 0 | 0 | none | | no deposit in any arm |

Null check (corrected geometry, other seed, vs corrected): LArIAT -0.21% (z -0.26); MOLLER +213% (z +0.70). Neither
null arm is measurable, so the noise estimates hold.

The MOLLER outcome carries almost no information. With no field and a point beam on axis, energy reached the sections
(radius about 0.73 m, 17 m downstream of the target) in only 8 (correct), 5 (null) and 12 (published) of 10000 events,
all in Driftpipe_end; the means are set by single events (largest deposits 9.4, 55.4 and 1.7 MeV). The precision is
60 to 300%, far above any effect a 10 um overlap could have. The LArIAT resolution (16 to 84% half-width over median)
was 0.495 corrected and 0.498 published; 96.9% and 96.5% of muons deposited energy in the active volume.

Expected size from the material displaced (not a test). LArIAT: the only overlap touching volTPCActive is the half of
each shield wire that protrudes 75 um into it, about 800 mm3 of titanium in all against 1.7e8 mm3 of active argon
(5e-6). MOLLER: the 10 um crescent over 25.4 mm is about 370 mm3, about 1e-4 of the neck's volume. Both are far below
the reached precision.

## Navigation messages
No Geant4 exception (warning or error) and no stuck-track message during the event loop of any of the 6 runs. The
only messages are 2 GeomSolids1001 warnings while MOLLER's GDML is read (a G4GenericTrap with re-ordered vertices and
an extruded solid with collinear vertices), identical in all three MOLLER arms and unrelated to the overlap. No run
failed. By the registered definition there is no navigation problem in either geometry.

## Reading
For both published geometries, the overlaps flagged in Exp 13 (LArIAT: 1670 wire findings of 33 um to 290 um; MOLLER:
one 10 um overlap) gave no measurable shift and no navigation problem. LArIAT reached a precision of 0.8% on the
energy in the active volume. MOLLER's registered outcome is dominated by a handful of events and constrains nothing
(precision about 60%). Nothing was "not done".

## Files (exp14_shallow/partC)
sim_gdml.py, make_lariat_corrected.py, make_moller_corrected.py, inspect_tree.py (tree listing used to locate the
volumes), run_partC.sh (driver; stdout run_partC_stdout.txt, stderr run_partC_stderr.txt), analyze_c.py ->
analyze_c_out.txt and analysis_c.json, runs/ (per-run JSON with per-event deposits, and the Geant4 log), timing/,
verify/ (edit logs and the overlap checks of the corrected files), geom/ (published copies and corrected copies).
