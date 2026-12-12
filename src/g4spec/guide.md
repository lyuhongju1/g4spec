# Writing a g4spec simulation

g4spec turns a short declarative spec into a checked Geant4 simulation. You describe the
detector, the particle source and the run; g4spec validates it, compiles it to GDML, runs
Geant4 in an isolated process and returns numbers plus a provenance record.

## Workflow

1. **Write** the spec (YAML or JSON).
2. **Validate** it. Fix every error; read the warnings. The report lists where each volume
   ends up, its mass, and what the beam axis passes through.
3. **Scan** it. A transport-only pass through real Geant4 navigation (about a second, no
   physics data needed). It confirms the geometry loads and gives path length, radiation
   lengths (X0) and nuclear interaction lengths per volume.
4. **Run** a short pilot (100 events), look at the result, then run the full statistics.

Never skip step 2: an invalid spec is refused by `run` anyway.

## A complete example

```yaml
name: sampling_calorimeter
world:
  material: G4_AIR
  size: [1 m, 1 m, 1 m]                  # full lengths; the world is centred on the origin
volumes:
  - name: absorber
    shape: {type: box, size: [20 cm, 20 cm, 2 mm]}
    material: G4_Pb
    position: [0, 0, 1 mm]               # centre of the first copy
    repeat: {count: 50, pitch: 6 mm, axis: z, anchor: first}
  - name: scintillator
    shape: {type: box, size: [20 cm, 20 cm, 4 mm]}
    material: G4_POLYSTYRENE
    position: [0, 0, 4 mm]
    repeat: {count: 50, pitch: 6 mm, axis: z, anchor: first}
    sensitive: true                      # record energy deposits here
source:
  particle: e-
  energy: 1 GeV                          # kinetic energy
  position: [0, 0, -10 cm]
  direction: [0, 0, 1]
physics:
  list: FTFP_BERT
run:
  events: 500
  seed: 1
```

## Rules that prevent most mistakes

- **Every length, energy, angle and density is a string with a unit**: `10 cm`, `300 um`,
  `1.5 GeV`, `90 deg`, `8.28 g/cm3`. A bare number is an error (bare `0` is allowed).
  Units: nm um mm cm m km | eV keV MeV GeV TeV | deg rad mrad | g/cm3 mg/cm3 kg/m3.
- **Sizes are full lengths**, never half lengths (unlike Geant4's C++ constructors).
- **`position` is the centre of the volume in its parent's frame.** The world's frame is
  centred on the origin. A daughter's position is relative to its parent's centre.
- **A volume inside another volume must be its daughter** (`parent: other`). Two volumes
  with the same parent may touch but must not overlap.
- **Every volume must lie completely inside its parent**, the world included.
- Names: letters, digits and underscores, starting with a letter. `world` is reserved.

## Shapes

| type | fields | notes |
|---|---|---|
| `box` | `size: [x, y, z]` | |
| `tube` | `rmax`, `length`, optional `rmin`, `phi_start`, `phi_delta` | axis along local z |
| `sphere` | `rmax`, optional `rmin` | `rmin` makes a shell |
| `cone` | `rmax1`, `rmax2`, `length`, optional `rmin1`, `rmin2` | radii at -length/2 (1) and +length/2 (2) |
| `trd` | `x1`, `x2`, `y1`, `y2`, `length` | full widths at -length/2 (1) and +length/2 (2) |

`rotation: [rx, ry, rz]` turns the volume about the parent's fixed x axis, then y, then z.
A tube points along z; `rotation: [0, 90 deg, 0]` lays it along x, `[90 deg, 0, 0]` along y.

## Repeating a volume

```yaml
repeat: {count: 50, pitch: 6 mm, axis: z}                      # a line of copies
repeat: {count: [5, 5, 1], pitch: [2.25 cm, 2.25 cm, 0]}       # a grid
```

- `anchor: center` (default) centres the whole grid on `position`.
  `anchor: first` makes `position` the first copy; the rest follow along `+pitch`.
- Copy number = `ix + nx * (iy + ny * iz)`. Results are reported per copy.
- The pitch must be at least the size of the volume in that direction.
- For a layered stack, give the absorber and the active layer the same `count` and `pitch`
  and offset their positions (as in the example above).

## Materials

Use Geant4's NIST names directly: `G4_AIR`, `G4_Galactic` (vacuum), `G4_Pb`, `G4_W`, `G4_Fe`,
`G4_Cu`, `G4_Al`, `G4_Si`, `G4_POLYSTYRENE`, `G4_PLASTIC_SC_VINYLTOLUENE`, `G4_PbWO4`, `G4_BGO`,
`G4_CESIUM_IODIDE`, `G4_SODIUM_IODIDE`, `G4_lAr`, `G4_WATER`, `G4_KAPTON`, `G4_MYLAR`,
`G4_STAINLESS-STEEL`, `G4_CONCRETE`. Search the full list of 309 with the materials tool.

Define anything else under `materials`:

```yaml
materials:
  LYSO:  {density: 7.1 g/cm3, composition: {Lu: 0.7145, Y: 0.0403, Si: 0.0637, O: 0.1815}}  # mass fractions, sum to 1
  Epoxy: {density: 1.2 g/cm3, formula: {C: 21, H: 25, Cl: 1, O: 5}}                          # atoms per molecule
  Mix:   {density: 5 g/cm3, composition: {G4_Pb: 0.6, G4_POLYSTYRENE: 0.4}}                  # mixture of materials
```

## Source

One primary particle per event. `particle` is a Geant4 name: `e-`, `e+`, `mu-`, `mu+`,
`gamma`, `pi-`, `pi+`, `kaon-`, `kaon+`, `kaon0L`, `proton`, `neutron`, `alpha`, `deuteron`.
`energy` is kinetic energy. Optional: `energy_sigma`, `position_sigma: [sx, sy, sz]`
(Gaussian beam spot), `angle_sigma` (Gaussian divergence), `isotropic: true`.

## Physics

- `FTFP_BERT`: the general-purpose high-energy default.
- `FTFP_BERT_EMZ`: the same hadronic physics with the most precise electromagnetic models;
  use it for thin sensors, low energies and precise shower shapes (slower).
- `QGSP_BIC_HP`, `Shielding`: low-energy hadrons and neutrons.
- Some reference lists cannot be built through geant4-pybind (for example `LBE`,
  `QGSP_BIC_AllHP`, the `_HPT` and most `Shielding` variants, and EM options on the
  `_INCLXX` lists); validation rejects them with `PHYSICS_LIST_UNSUPPORTED`.
- `production_cut` (default `0.7 mm`): secondaries that would travel less than this are
  not produced as separate particles. Keep it well below the thinnest sensitive layer.

## What you get back

`scan` returns, per volume, the mean path length and the material traversed in units of X0
and nuclear interaction length.

`run` returns `summary`:

- `total`: energy deposited in all sensitive volumes per event: `mean`, `std`, `median`,
  `resolution` (std / mean), `resolution68` (half-width of the central 68% / median, robust
  against tails), `fraction_of_beam_energy`, and a `histogram`.
- `volumes[]`: the same per sensitive volume, plus `per_copy.mean_per_copy`: mean energy
  in each copy (the longitudinal shower profile for a layered stack).
- `timing`, `notes`, and the files `events.parquet` (one row per event) and `cells.parquet`
  (one row per event, volume and copy with a deposit).
- `provenance`: spec hash, GDML hash, seed, Geant4 version, physics list, data hash. The
  same spec and seed always give the same data hash.

All energies in results are in MeV, all lengths in mm.

## Reading a calorimeter result

- A sampling calorimeter only sees part of the energy: `fraction_of_beam_energy` is the
  sampling fraction (a few percent to 20% is normal). Compare energies after dividing by it.
- The stochastic term is `resolution * sqrt(E / GeV)`. For electromagnetic sampling
  calorimeters it is typically 5 to 20% / sqrt(E); for homogeneous crystals 1 to 3%.
- If `resolution` is much larger than `resolution68`, events are leaking or missing the
  detector: check the depth in X0 from the scan (about 20 to 25 X0 contains a GeV shower)
  and the lateral size (a Moliere radius is about 1 to 4 cm in dense absorbers).
- Statistical precision of a resolution from N events is about 1 / sqrt(2N): 500 events
  give 3%, 5000 give 1%.

## Cost

CPU time for a shower grows roughly in proportion to the particle energy. Start with
`events: 100`, read `timing.events_per_s`, then scale up. `max_seconds` stops a run cleanly
when the budget is used up and reports the events completed so far.

## Limits of this version

One primary per event; no magnetic fields; no optical photons; shapes limited to the five
above (no boolean solids); scoring is energy deposit per event, volume and copy (no
step-level hits or timing); ions other than alpha, deuteron, triton and He3 are not
available as sources.
