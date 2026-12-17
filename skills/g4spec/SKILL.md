---
name: g4spec
description: Run Geant4 detector simulations from a short declarative spec with the g4spec command-line tool. Use when asked to simulate particles in a detector, estimate energy deposits or calorimeter resolution, check a detector geometry for overlaps, or compute material budgets in radiation lengths.
---

# g4spec: Geant4 from a declarative spec

`g4spec` turns a YAML or JSON spec (world, volumes, source, physics, run) into a validated
Geant4 simulation and returns structured results. Add `--json` to any command for
machine-readable output. Exit status: 0 success, 1 invalid spec or failed run, 2 usage error.

## Before the first spec

Run `g4spec guide` and read it once. It is the complete format reference (about 150 lines).
`g4spec examples` lists working specs; `g4spec examples NAME -o file.yaml` saves one to start from.
`g4spec doctor` shows whether full-physics runs are possible on this machine.

## Workflow

1. Write the spec to a file.
2. `g4spec validate spec.yaml --json`
   Repeat until `ok` is true. Each issue has `code`, `path` (where in the spec), `message`
   and usually a `hint` with the concrete fix. Apply the hints literally. Read warnings.
   Check `summary.volumes[].bounds_mm` and `summary.beam_axis` against what you intended.
3. `g4spec scan spec.yaml --json`
   Transport-only pass through real Geant4 (about a second, no physics data needed).
   Confirms the geometry loads without overlaps and reports path length, `x0` (radiation
   lengths) and `lambda_int` (interaction lengths) per volume.
4. `g4spec run spec.yaml --events 100 --json`
   Pilot run. Read `summary.timing.events_per_s` to estimate the cost of the full run.
5. `g4spec run spec.yaml --json` for the full statistics, or with `--max-seconds N` for a
   time budget. For long runs use `--wait 60`: if the result has `"state": "running"`,
   poll with `g4spec status RUN_ID --wait 60 --json`.

## Rules that prevent most errors

- Every length, energy, angle and density is a string with a unit: `"10 cm"`, `"1 GeV"`,
  `"90 deg"`, `"8.28 g/cm3"`. Bare numbers are rejected (bare `0` is fine).
- Sizes are full lengths, not half lengths.
- `position` is the centre of a volume in its parent's frame; the world is centred on the origin.
- A volume inside another must declare it: `parent: other_volume`. Siblings may touch,
  never overlap. Everything must fit inside its parent.
- To cut a hole, bore or cavity, place a daughter volume of the filling material (often
  `G4_AIR` or `G4_Galactic`) inside the solid with `parent:`. Nested volumes give
  holes, wells, wrapped crystals and pipes with walls.
- Materials are Geant4 NIST names (`G4_Pb`, `G4_Si`, `G4_AIR`, `G4_PbWO4`, ...). Find them
  with `g4spec materials KEYWORD`. Define others under `materials:`.
- Mark the volumes to read out with `sensitive: true`.
- Particle names are Geant4's: `e-`, `mu-`, `gamma`, `pi+`, `proton`, `neutron`.

## Reading results

`state` is one of `completed`, `stopped` (time budget or cancel; partial statistics),
`running`, `invalid` (fix `issues`), `blocked` (see `error.hint`, e.g. datasets missing),
`failed` (see `error` and `log_tail`).

In `summary` of a run (energies in MeV):

- `total.mean`, `total.std`, `total.fraction_of_beam_energy`
- `total.resolution` = std/mean, with `resolution_err`; `total.resolution68` is robust
  against tails. If they differ a lot, the shower leaks or events miss the detector.
- `volumes[].per_copy.mean_per_copy`: mean energy per copy, e.g. the longitudinal shower
  profile of a layered stack; `peak_copy` is the layer of the shower maximum.
- `notes`: caveats to pass on (few events, early stop, events without deposit).

Per-event data: `events.parquet`; per-copy data: `cells.parquet`, both in `run_dir`.
`provenance` holds the hashes, seed and versions; quote `run_id` when reporting a result.

## Reporting

State the number of events and the statistical uncertainty (`resolution_err`, or
1/sqrt(2N) relative for a resolution). Report anything in `notes` and any validation
warning that was not resolved. Results are cached: an identical request returns the stored
run (`"cached": true`); change `seed` for an independent sample.

## If something is missing

- `GEANT4_DATA_MISSING`: full-physics runs need Geant4's datasets. `g4spec setup-data`
  downloads them (roughly 1 GB). Ask before starting a download of that size. `validate`
  and `scan` work without them.
- A shape, field or scoring quantity the guide does not list is not supported; say so
  rather than approximating silently.
