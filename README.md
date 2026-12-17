# g4spec

Agent-friendly Geant4: **a short spec in, a validated simulation out.**

You describe a detector, a particle source and a run in a few lines of YAML or JSON.
g4spec checks it, compiles it to GDML, runs Geant4 in an isolated process, and returns
summary numbers, Parquet tables and a provenance record. The same library is exposed as a
command-line tool, a Python API and an MCP server, so a person and an AI agent use the
same thing.

It exists because agents (and people) rarely fail on the physics of a simple detector
study. They fail on the plumbing: half-lengths versus full lengths, a missing unit, a
daughter volume placed as a sibling, an overlap Geant4 only warns about, an interactive
prompt in a subprocess, a 10,000-line log with the one fatal line in the middle.

```
spec.yaml ──> validate ──> GDML ──> Geant4 worker ──> summary.json, events.parquet,
               │  ms                  (own process)     cells.parquet, provenance.json
               └─ structured errors: code, path into the spec, message, hint
```

## Status

Version 0.1.3, an early but tested first version. 0.1.3 warns when the containment search refines only the 20 copies of a repeated volume nearest its parent's wall (CONTAINMENT_CHECK_TRUNCATED), a limit that earlier versions applied silently, and its guide explains how to build holes as daughter volumes. 0.1.1 fixed a crash in the run summary when every event deposits the same energy. 0.1.2 sends two boxes whose rotations differ by any amount to the full separating-axis test; 0.1.1 treated rotations within about 10^-5 as equal, which can miss an overlap of a few micrometers between long, nearly parallel boxes. The study results were produced with 0.1.1 or earlier, as `study/README.md` records.

| Capability | State |
|---|---|
| Spec schema, units, materials | Tested |
| Validation (overlaps, containment, source, names, cuts) | Tested; verdicts agree with Geant4's own overlap check on every test case |
| GDML compilation | Tested; Geant4 rebuilds the same solids, materials and placements |
| Transport-only scan (`scan`) | Tested against Geant4 11.4.1: path lengths agree with an independent ray trace to 1e-6 mm |
| Run management (cache, time budget, cancel, crash handling, provenance) | Tested with real Geant4 workers |
| CLI and MCP server | Tested end to end |
| Full-physics runs (`run`) | Tested on Windows 11 with the Geant4 11.4.1 datasets. All 9 acceptance tests in `tests/test_physics.py` pass (a 1 GeV sampling calorimeter, linearity and 1/sqrt(E) scaling, events table against summary, a muon in a tile, PbWO4 containment, a NaI photopeak, reproducibility, a time budget, an unknown particle). Also passed on Linux with the datasets installed (238 tests, `study/linux_replication`). |
| Physics lists | 18 of the 36 reference lists build and initialize through geant4-pybind 0.1.3, among them FTFP_BERT, QGSP_BIC_HP, QBBC and Shielding. EM options such as `_EMZ` and `_LIV` are accepted on 13 of them. Validation rejects the other lists with `PHYSICS_LIST_UNSUPPORTED`. |

Tested on Linux with Python 3.13 and on Windows 11 with Python 3.12, both with geant4-pybind
0.1.3 (Geant4 11.4.1), pydantic 2.13 or later and `mcp` 2.3. Full-physics runs have so far
been run on Windows only. The MCP server also has an import path for `mcp` 1.x, which was not exercised.

## Install

```bash
pip install -e .            # from this directory; pulls numpy, pydantic, pyyaml, pyarrow, geant4-pybind, mcp
g4spec doctor               # shows what works on this machine
g4spec setup-data           # once: downloads the Geant4 physics datasets (needed for `run` only)
```

`validate`, `compile` and `scan` need no datasets. `setup-data` uses geant4-pybind's own
downloader without its interactive prompt; if you already have a Geant4 data directory,
set `GEANT4_DATA_DIR` instead.

After `setup-data`, run the physics acceptance tests once to check the installation.

```bash
pip install pytest
pytest -m physics           # 9 tests; they compare against textbook numbers with wide bands
```

## Quick start

```bash
g4spec examples sampling_calorimeter -o calo.yaml
g4spec validate calo.yaml           # milliseconds: errors with hints, layout, beam-axis material
g4spec scan calo.yaml               # about a second: real Geant4 navigation, no physics
g4spec run calo.yaml --events 100   # pilot run
g4spec run calo.yaml                # full statistics (cached: asking twice does not recompute)
```

A spec looks like this (`g4spec guide` prints the full authoring guide):

```yaml
name: sampling_calorimeter
world: {material: G4_AIR, size: [1 m, 1 m, 1 m]}
volumes:
  - name: absorber
    shape: {type: box, size: [20 cm, 20 cm, 2 mm]}
    material: G4_Pb
    position: [0, 0, 1 mm]
    repeat: {count: 50, pitch: 6 mm, axis: z, anchor: first}
  - name: scintillator
    shape: {type: box, size: [20 cm, 20 cm, 4 mm]}
    material: G4_POLYSTYRENE
    position: [0, 0, 4 mm]
    repeat: {count: 50, pitch: 6 mm, axis: z, anchor: first}
    sensitive: true
source: {particle: e-, energy: 1 GeV, position: [0, 0, -10 cm], direction: [0, 0, 1]}
physics: {list: FTFP_BERT}
run: {events: 500, seed: 1}
```

What validation says when the scintillator is shifted by 1 mm into the lead:

```
[ERROR] VOLUME_OVERLAP at volumes[1]: 'absorber' copy 0 and 'scintillator' copy 0 overlap by 1 mm along z (50 overlapping pairs in total).
        hint: Separate them by at least 1 mm along z, e.g. shift 'scintillator' by +1 mm in z. If one is meant to sit inside the other, make it a daughter with 'parent'.
```

## For agents

### MCP server

```json
{"mcpServers": {"g4spec": {"command": "g4spec-mcp"}}}
```

Tools: `guide`, `list_examples`, `get_example`, `search_materials`, `validate_spec`,
`compile_gdml`, `scan_geometry`, `run_simulation`, `get_run`, `cancel_run`, `list_runs`,
`environment`. Long runs return `state: running` with a `run_id` after `wait_seconds`;
poll with `get_run`.

### Command line

Every command takes `--json`. Exit status is 0 on success, 1 for an invalid spec or a
failed run, 2 for a usage error. `skills/g4spec/SKILL.md` is a ready-made skill file
that teaches an agent the workflow.

### Python

```python
from g4spec import runner
from g4spec.validate import validate

report = validate("calo.yaml")                  # report.ok, report.issues, report.summary
result = runner.scan("calo.yaml")               # transport only
result = runner.run("calo.yaml", events=100)    # full physics; result["summary"], result["provenance"]
```

## What gets checked before a run

- Every dimensional value has a unit of the right kind; unknown fields are rejected with
  the closest valid name (`radius` → `rmax`, `hz` → "length, the full length").
- Materials resolve against Geant4's 309 NIST materials or the spec's own definitions, with
  suggestions (`lead` → `G4_Pb`) and recipes for common non-NIST materials (LYSO, G10).
- Every volume lies inside its parent; siblings do not overlap (exact for boxes at any
  rotation; for curved solids, surface sampling followed by a local search for the deepest
  common point, which finds overlaps down to about 1 um); a volume sitting inside a sibling gets the
  "make it a daughter" fix with the position already converted to the parent's frame.
- Repeats: pitch versus size, how many copies fit.
- Source inside the world, known particle and physics-list names, a production cut that is
  too coarse for the thinnest sensitive layer, a beam that misses every sensitive volume.
- A summary of what was built: bounds of every volume in world coordinates, masses, and
  the material along the beam axis in radiation and interaction lengths.

Before any simulation, Geant4's own overlap check runs on the loaded geometry as a second
opinion. Overlaps block a run unless `--allow-overlaps` is given explicitly.

## What you get

```
g4spec_runs/<name>-<mode>-<hash>/
  spec.json            normalised spec (all quantities in mm, MeV, rad, g/cm3)
  spec.input.txt       the spec as given
  geometry.gdml        what Geant4 loaded
  validation.json      the validation report
  events.parquet       one row per event: primary, total, per-volume values
  cells.parquet        one row per (event, volume, copy) with a deposit
  summary.json         mean, spread, resolution, per-copy profile, timing, notes
  provenance.json      hashes of spec/GDML/data, seed, versions, datasets, file checksums
  g4.log               everything Geant4 printed
```

The run id is derived from the normalised spec, the mode and the software versions.
The same spec and seed give the same `data_sha256`; asking again returns the stored run.

## How it was checked

`pytest` runs three tiers and skips the ones a machine cannot run, saying why.

| Tier | Needs | Tests | What it shows |
|---|---|---|---|
| core | numpy, pydantic | 184 | units, schema errors and hints, materials (X0 of custom mixtures equals Geant4's to 12 digits), solids against Monte Carlo and dense sampling, validation cases, GDML output, summaries, CLI |
| `geant4` | geant4-pybind | 33 | Geant4 agrees with g4spec on solid volumes, material properties, the volume containing each of about 20,000 random points, the path of every ray through every volume and copy, and the overlap verdict for ten cases; plus run management, failure handling and the MCP workflow |
| `physics` | physics datasets | 9 | sampling fraction, resolution and shower maximum of a Pb/scintillator calorimeter, 1/sqrt(E) scaling, a muon in a scintillator tile, containment in PbWO4, a photopeak, reproducibility |

## Limits of this version

- One primary particle per event; no magnetic or electric fields; no optical photons.
- Five shapes (box, tube, sphere, cone, trapezoid); no boolean solids, polycones or meshes.
- Scoring is energy deposit per event, volume and copy. No step-level hits, timing or
  particle-type breakdown.
- Tables are written as Parquet only; there is no ROOT file output yet.
- Per-copy results use one copy index. A sensitive volume replicated at two levels of the
  tree is summed over the outer level (validation warns; the fix is a flat grid repeat).
- Single-threaded runs (this is what makes them reproducible bit for bit).
- The transport scan and the full run are separate Geant4 processes; there is no
  visualisation.
- Tested on Linux and Windows 11. On Windows, Smart App Control blocks the unsigned
  geant4-pybind library; `g4spec doctor` reports this as an import failure.
- geant4-pybind cannot build some reference physics lists (see the status table).

## Development

```bash
pip install -e ".[dev]"      # pytest and pandas for the tests
pytest                       # everything this machine can run
pytest -m "not geant4"       # pure-Python tier only
python tools/gen_tables.py   # regenerate the material/particle tables from the installed Geant4
```

Layout: `spec.py` (schema), `units.py`, `materials.py`, `geometry.py` (solids, placement
tree, ray trace), `validate.py`, `gdml.py`, `runner.py` (parent side), `_worker.py`
(Geant4 side), `analysis.py`, `cli.py`, `mcp_server.py`.

## License

MIT. See [LICENSE](LICENSE). Copyright (c) 2026 Hong Joo Ryoo.

## Study materials

The `study/` folder holds the code, inputs, pre-registrations and summary results of the study that accompanies
g4spec. See `study/README.md`.

## Citation

If you use g4spec, please cite it as described in [CITATION.cff](CITATION.cff). The archived release, including the agent
transcripts in `study/transcripts/`, is on Zenodo at [doi:10.5281/zenodo.25137828](https://doi.org/10.5281/zenodo.25137828).
