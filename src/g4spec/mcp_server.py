"""MCP server: the same library as the CLI, exposed as tools for AI agents.

Start it with ``g4spec-mcp`` (or ``g4spec mcp``) over stdio.  Example client config::

    {"mcpServers": {"g4spec": {"command": "g4spec-mcp"}}}

Works with both generations of the MCP Python SDK (``mcp`` 1.x and 2.x).
"""
from __future__ import annotations

import pathlib
from typing import Any

import anyio

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from . import __version__, runner
from .cli import EXAMPLES, example_list, example_text, guide_text
from .gdml import compile_gdml as _compile_gdml
from .gdml import gdml_hash
from .materials import search_materials as _search_materials
from .validate import validate

INSTRUCTIONS = """\
g4spec runs Geant4 detector simulations from a short declarative spec (YAML or JSON).

Workflow: 1) call `guide` once to learn the spec format; 2) write a spec and call
`validate_spec` until it reports ok (errors carry a path and a hint); 3) call
`scan_geometry` for a fast transport-only check of what the beam passes through;
4) call `run_simulation` with a small number of events, then scale up.

Every dimensional value is a string with a unit ("10 cm", "1 GeV"). Sizes are full
lengths. A volume inside another must name it as `parent`. Results are in MeV and mm.
Long runs: `run_simulation` returns `state: running` with a run_id after `wait_seconds`;
poll with `get_run`.
"""

try:
    server = _Server("g4spec", instructions=INSTRUCTIONS, version=__version__)
except TypeError:  # mcp 1.x has no version argument
    server = _Server("g4spec", instructions=INSTRUCTIONS)

SpecInput = dict[str, Any] | str


async def _thread(func, *args, **kwargs):
    return await anyio.to_thread.run_sync(lambda: func(*args, **kwargs))


@server.tool()
def guide() -> str:
    """How to write a g4spec spec: conventions, shapes, repeats, materials, source, physics, and how to read results. Read this before writing your first spec."""
    return guide_text()


@server.tool()
def list_examples() -> list[dict[str, str]]:
    """List the example specs that ship with g4spec (name and one-line description)."""
    return example_list()


@server.tool()
def get_example(name: str) -> str:
    """Return an example spec as YAML text. Names come from list_examples, e.g. 'sampling_calorimeter'."""
    try:
        return example_text(name)
    except KeyError:
        return f"No example named '{name}'. Available: {', '.join(EXAMPLES)}."


@server.tool()
def search_materials(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Search Geant4's 309 NIST materials by name, alias or keyword ('lead', 'scintillator', 'PbWO4', 'steel').

    Returns name, density (g/cm3), radiation length X0 (cm), nuclear interaction length (cm) and state.
    Use the returned name (e.g. 'G4_Pb') as a volume's material. An empty result means the material
    must be defined under 'materials' in the spec.
    """
    return _search_materials(query, max(1, min(limit, 50)))


@server.tool()
async def validate_spec(spec: SpecInput) -> dict[str, Any]:
    """Check a spec without running Geant4 (takes milliseconds).

    `spec` is the spec as a JSON object, as YAML/JSON text, or the path of a .yaml/.json file.
    Returns {ok, n_errors, n_warnings, issues[], summary}. Each issue has severity, a stable code,
    the path into the spec, a message and usually a concrete hint for the fix. `summary` lists each
    volume's world-coordinate bounds, copies and mass, and `beam_axis`: what the source direction
    passes through, in mm, radiation lengths and interaction lengths. Checks include units, unknown
    fields, materials, volumes overlapping or sticking out of their parent, the source position,
    particle and physics-list names, and a production cut that is too coarse for thin sensors.
    """
    report = await _thread(validate, spec)
    return report.to_dict()


@server.tool()
async def compile_gdml(spec: SpecInput, output_path: str | None = None) -> dict[str, Any]:
    """Validate a spec and compile it to GDML, the geometry format Geant4 and ROOT read.

    With `output_path` the GDML is written there; otherwise it is returned as text when it is
    smaller than 50 kB. Returns the SHA-256 of the GDML and of the normalised spec. Refuses a
    spec with errors and returns the issues instead.
    """
    report = await _thread(validate, spec)
    if not report.ok:
        return {"ok": False, **report.to_dict()}
    text = _compile_gdml(report.spec, check=False)
    out: dict[str, Any] = {"ok": True, "bytes": len(text.encode()), "gdml_sha256": gdml_hash(text),
                           "spec_sha256": report.spec.spec_hash()}
    if output_path:
        path = pathlib.Path(output_path).expanduser()
        path.write_text(text, newline="\n")
        out["path"] = str(path.resolve())
    elif out["bytes"] <= 50_000:
        out["gdml"] = text
    else:
        out["note"] = "GDML is larger than 50 kB; pass output_path to write it to a file."
    return out


@server.tool()
async def scan_geometry(spec: SpecInput, events: int | None = None, seed: int | None = None) -> dict[str, Any]:
    """Transport-only pass through the real Geant4 geometry: fast, and needs no physics datasets.

    Shoots straight, non-interacting rays from the spec's source and reports, per volume, the mean
    path length (mm) and the material crossed in radiation lengths (x0) and nuclear interaction
    lengths (lambda_int), plus Geant4's own overlap check. Use it after validate_spec and before
    run_simulation, e.g. to confirm that a calorimeter is deep enough or that the beam reaches the
    sensitive volumes. `events` defaults to 1 for a pencil beam, or up to 1000 when the source has a
    spread or is isotropic.
    """
    return await _thread(runner.scan, spec, events=events, seed=seed)


@server.tool()
async def run_simulation(spec: SpecInput, events: int | None = None, seed: int | None = None,
                         max_seconds: float | None = None, wait_seconds: float = 60.0) -> dict[str, Any]:
    """Run the full-physics Geant4 simulation and return the energy deposited in the sensitive volumes.

    `events` and `seed` override the spec's run section. `max_seconds` is a time budget for the event
    loop: the run stops cleanly when it is used up and reports the events finished so far.
    The call waits up to `wait_seconds`; if the run is still going it returns {state: "running",
    run_id, progress} and you fetch the result later with get_run. An identical request (same spec,
    seed and versions) returns the stored result immediately.

    On success: {state: "completed", run_id, run_dir, summary, provenance}. `summary.total` has
    mean, std, resolution (std/mean), resolution68 (robust), fraction_of_beam_energy and a histogram,
    in MeV; `summary.volumes[]` has the same per sensitive volume and the mean deposit per copy.
    Other states: "invalid" (issues[] to fix), "blocked" (error with a hint, e.g. physics datasets
    not installed), "failed" (error, log_tail).
    """
    return await _thread(runner.run, spec, events=events, seed=seed, max_seconds=max_seconds,
                         wait_seconds=max(0.0, min(wait_seconds, 3600.0)))


@server.tool()
async def get_run(run_id: str, wait_seconds: float = 0.0) -> dict[str, Any]:
    """State, progress or result of a run started earlier. Waits up to `wait_seconds` for it to finish."""
    if wait_seconds > 0:
        return await _thread(runner.wait, run_id, min(wait_seconds, 3600.0))
    return await _thread(runner.status, run_id)


@server.tool()
async def cancel_run(run_id: str) -> dict[str, Any]:
    """Stop a running simulation after its current event. Events already simulated are kept and summarised."""
    return await _thread(runner.cancel, run_id)


@server.tool()
async def list_runs() -> list[dict[str, Any]]:
    """List stored runs, newest first: run_id, state, mode, spec name and event counts."""
    return await _thread(runner.list_runs)


@server.tool()
async def environment() -> dict[str, Any]:
    """What this installation can do: versions, whether Geant4 is importable, and whether the physics
    datasets needed by run_simulation are installed (scan_geometry and validate_spec never need them)."""
    return await _thread(runner.geant4_status)


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
