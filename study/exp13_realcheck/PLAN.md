# Exp 13: g4spec's validator on published detector geometries (plan, written before any file was checked)

Requested by the author on 2026-12-15. CPU only, no API spend. Results are reported to the author before any paper text
changes.

## Files, chosen by a fixed rule before checking
- Experiments: for each public LArSoft experiment repository, the GDML file that its geometry FHiCL configuration names
  as the default, in its no-wires variant where the repository provides one (wire planes hold up to tens of thousands of
  wires and are excluded for tractability; LArIAT has no such variant and is used with wires).
  - SBND: sbndcode `geometry_sbnd.fcl` -> `sbnd_geometry_file_nowires` = sbnd_v02_06_nowires.gdml
  - MicroBooNE: ubcore `geometry_microboone.fcl` -> microboonev12.gdml -> microboonev12_nowires.gdml
  - DUNE far detector: dunecore `geometry_dune.fcl` `dunefd_geo` -> dune10kt_v1.gdml -> dune10kt_v1_nowires.gdml
  - LArIAT: lariatsoft `geometry_lariat.fcl` -> lariat.gdml
- Geant4 examples: every .gdml file in examples/extended/persistency/gdml/G01 of the geant4/geant4 repository, with the
  files they include.
- Each file is stored in its own directory with its source URL, commit and SHA-256 (sources.json).

## Checks
- g4spec: the validator's own containment and overlap checks (`_check_containment`, `_check_overlaps` of g4spec 0.1.1,
  unchanged), applied to every mother volume and its daughters, read from the GDML by `gdml_import.py`. Only solids
  g4spec supports enter (box, tube or tube segment, sphere with full angles, cone with full phi, trd). A daughter whose
  solid or whose mother's solid is outside that set is skipped and counted. Coverage is reported as the share of
  placements checked.
- Geant4: G4VPhysicalVolume::CheckOverlaps on every placement, at 1000 and at 10000 surface points, tolerance 0, through
  geant4-pybind's G4GDMLParser (as in exp1_overlap/g4check.py).

## Reported
Per file: placements, coverage, problems found by each method, depth of each, which ones Geant4 misses at each
resolution and which ones g4spec misses. Any problem found in a released experiment geometry is checked by hand before it
is called real.

## Amendment 1 (2026-12-15, written before any of these files was checked)
Requested by the author after the first results.
- History: for SBND and MicroBooNE, every earlier no-wires release in the same repositories is checked with g4spec, to
  see when each finding first appears; the issue trackers are searched for reports of them.
- Outside LArSoft: a GitHub code search for GDML files (`physvol extension:gdml`, run 2026-12-15) was tallied by
  repository. Excluding LArSoft repositories and forks, Geant4, tool and test-data repositories and personal accounts,
  the two experiment-owned repositories with the most GDML files are JeffersonLab/remoll (MOLLER) and
  LDMX-Software/ldmx-sw (LDMX). From each, the geometry its program loads by default is checked, exactly as above
  (g4spec, Geant4 at 1000 and 10000 points, adjudication of disputes at 10^6 points).
- LDMX's simulator has no default detector. The rule then takes the detector named most often in the repository's own
  Python configurations (tallied 2026-12-15 before checking): ldmx-det-v15-8gev (13 uses). MOLLER: remoll's
  remollDetectorConstruction sets geometry/mollerMother.gdml as default.
