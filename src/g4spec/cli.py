"""Command-line interface.  Every command prints text for people, or JSON with ``--json``.

Exit status: 0 on success; 1 when the spec is invalid, a run failed or could not start;
2 on a usage error.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from importlib import resources
from typing import Any

from . import __version__

EXAMPLES = ("sampling_calorimeter", "crystal_calorimeter", "silicon_telescope", "shielded_scintillator")


# --------------------------------------------------------------------------- shared helpers
def guide_text() -> str:
    return resources.files("g4spec").joinpath("guide.md").read_text()


def example_text(name: str) -> str:
    name = name.removesuffix(".yaml")
    if name not in EXAMPLES:
        raise KeyError(name)
    return resources.files("g4spec.examples").joinpath(f"{name}.yaml").read_text()


def example_list() -> list[dict[str, str]]:
    out = []
    for name in EXAMPLES:
        text = example_text(name)
        description = next((ln.split(":", 1)[1].strip() for ln in text.splitlines() if ln.startswith("description:")), "")
        out.append({"name": name, "description": description})
    return out


def _source(arg: str) -> Any:
    return sys.stdin.read() if arg == "-" else pathlib.Path(arg)


def _emit(payload: Any) -> None:
    print(json.dumps(payload, indent=1, default=str))


def format_issues(issues: list[dict]) -> str:
    lines = []
    for i in issues:
        where = f" at {i['path']}" if i.get("path") else ""
        lines.append(f"[{i['severity'].upper()}] {i['code']}{where}: {i['message']}")
        if i.get("hint"):
            lines.append(f"        hint: {i['hint']}")
    return "\n".join(lines)


def format_result(result: dict[str, Any]) -> str:
    """Readable rendering of what ``runner.start`` / ``runner.status`` return."""
    state = result.get("state")
    lines = []
    if state == "invalid":
        return format_issues(result.get("issues", [])) + "\n\n" + result.get("message", "invalid spec")
    if state == "blocked":
        err = result["error"]
        return f"cannot start: {err['code']}: {err['message']}\n  hint: {err.get('hint', '')}"
    head = f"run {result.get('run_id')}  [{state}]"
    if result.get("cached"):
        head += "  (cached result: same spec, seed and versions)"
    lines.append(head)
    if "progress" in result:
        p = result["progress"]
        lines.append(f"  {result.get('events_done', 0)} / {result.get('events_requested')} events, "
                     f"{p.get('elapsed_s', 0)} s elapsed, about {p.get('eta_s', '?')} s left")
    if "error" in result:
        err = result["error"]
        lines.append(f"  error {err['code']}: {err['message']}")
        if err.get("hint"):
            lines.append(f"  hint: {err['hint']}")
        for ln in result.get("log_tail", [])[-8:]:
            lines.append(f"    | {ln}")
    summary = result.get("summary")
    if summary:
        timing = summary.get("timing", {})
        lines.append(f"  {summary['events']} events in {timing.get('wall_s')} s"
                     + (f" ({timing.get('events_per_s')} events/s)" if timing.get("events_per_s") else ""))
        if summary["mode"] == "run":
            beam = summary["beam"]
            t = summary["total"]
            lines.append(f"  beam: {beam['particle']} at {beam['energy_MeV']:g} MeV, physics {summary.get('physics', {}).get('list')}")
            if t.get("n"):
                lines.append(f"  total deposit in sensitive volumes: mean {t['mean']:g} MeV "
                             f"({100 * t.get('fraction_of_beam_energy', 0):.3g}% of beam energy), std {t['std']:g} MeV")
                if "resolution" in t:
                    lines.append(f"  resolution std/mean = {100 * t['resolution']:.3g}% +- {100 * t['resolution_err']:.2g}%"
                                 + (f"   robust (68% half-width / median) = {100 * t['resolution68']:.3g}%"
                                    if "resolution68" in t else ""))
            for v in summary["volumes"]:
                extra = ""
                if "per_copy" in v and "peak_copy" in v["per_copy"]:
                    extra = f", peak in copy {v['per_copy']['peak_copy']} of {v['per_copy']['n_copies']}"
                if v.get("n"):
                    lines.append(f"    {v['name']:<18} mean {v['mean']:g} MeV, hit in {100 * v.get('hit_fraction', 0):.3g}% of events{extra}")
        else:
            t = summary["total"]
            if t.get("x0"):
                label = "along the source direction" if summary["events"] == 1 else f"mean over {summary['events']} rays"
                lines.append(f"  {label}: {t['x0']['mean']:g} X0, {t['lambda_int']['mean']:g} lambda_int, "
                             f"{t['path_mm']['mean']:g} mm")
                if "max" in t["x0"]:
                    lines.append(f"  range over rays: {t['x0']['min']:g} to {t['x0']['max']:g} X0")
            for v in summary["volumes"]:
                if v["mean_path_mm"] > 0:
                    flag = "  SENSITIVE" if v.get("sensitive") else ""
                    lines.append(f"    {v['name']:<18} {v['mean_path_mm']:10.5g} mm  {v['x0']:9.4g} X0  "
                                 f"{v['lambda_int']:9.4g} lambda_int{flag}")
        for note in summary.get("notes", []):
            lines.append(f"  note: {note}")
    for w in result.get("validation_warnings", []):
        lines.append(f"  warning {w['code']}: {w['message']}")
    if result.get("run_dir"):
        lines.append(f"  files: {result['run_dir']}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- commands
def _cmd_guide(args) -> int:
    print(guide_text())
    return 0


def _cmd_schema(args) -> int:
    from .spec import json_schema

    _emit(json_schema())
    return 0


def _cmd_examples(args) -> int:
    if not args.name:
        if args.json:
            _emit(example_list())
        else:
            for e in example_list():
                print(f"{e['name']:<24} {e['description']}")
            print("\nPrint one with: g4spec examples NAME   (add -o FILE to save it)")
        return 0
    try:
        text = example_text(args.name)
    except KeyError:
        print(f"no example '{args.name}'. Available: {', '.join(EXAMPLES)}", file=sys.stderr)
        return 1
    if args.output:
        pathlib.Path(args.output).write_text(text, newline="\n")
        print(f"wrote {args.output}")
    else:
        print(text, end="")
    return 0


def _cmd_materials(args) -> int:
    from .materials import search_materials

    rows = search_materials(args.query or "", args.limit)
    if args.json:
        _emit(rows)
    elif not rows:
        print(f"no NIST material matches '{args.query}'. Define your own under 'materials' (see `g4spec guide`).")
    else:
        print(f"{'name':<34}{'density g/cm3':>14}{'X0 cm':>12}{'lambda_int cm':>15}  state")
        for r in rows:
            print(f"{r['name']:<34}{r['density_g_cm3']:>14.5g}{r['x0_cm']:>12.5g}{r['lambda_int_cm']:>15.5g}  {r['state']}")
    return 0


def _cmd_validate(args) -> int:
    from .validate import validate

    report = validate(_source(args.spec))
    if args.json:
        _emit(report.to_dict())
    else:
        print(report.format())
    return 0 if report.ok else 1


def _cmd_compile(args) -> int:
    from .gdml import compile_gdml, gdml_hash
    from .validate import validate

    report = validate(_source(args.spec))
    if not report.ok:
        if args.json:
            _emit(report.to_dict())
        else:
            print(format_issues([i.to_dict() for i in report.issues]), file=sys.stderr)
            print("\nnot compiled: the spec has errors", file=sys.stderr)
        return 1
    text = compile_gdml(report.spec, check=False)
    out = pathlib.Path(args.output)
    out.write_text(text, newline="\n")
    payload = {"path": str(out.resolve()), "bytes": len(text.encode()), "gdml_sha256": gdml_hash(text),
               "spec_sha256": report.spec.spec_hash()}
    if args.json:
        _emit(payload)
    else:
        print(f"wrote {out} ({payload['bytes']} bytes, sha256 {payload['gdml_sha256'][:16]})")
    return 0


def _finish(result: dict, as_json: bool) -> int:
    if as_json:
        _emit(result)
    else:
        print(format_result(result))
    return 0 if result.get("state") in ("completed", "stopped", "starting", "running") else 1


def _cmd_scan(args) -> int:
    from . import runner

    result = runner.scan(_source(args.spec), events=args.events, seed=args.seed, runs_dir_=args.runs_dir,
                         force=args.force, allow_overlaps=args.allow_overlaps)
    return _finish(result, args.json)


def _cmd_run(args) -> int:
    from . import runner

    wait = 0 if args.no_wait else args.wait
    result = runner.run(_source(args.spec), events=args.events, seed=args.seed, max_seconds=args.max_seconds,
                        wait_seconds=wait, runs_dir_=args.runs_dir, force=args.force, cells=not args.no_cells,
                        allow_overlaps=args.allow_overlaps)
    return _finish(result, args.json)


def _cmd_status(args) -> int:
    from . import runner

    result = runner.wait(args.run_id, args.wait, args.runs_dir) if args.wait else runner.status(args.run_id, args.runs_dir)
    return _finish(result, args.json)


def _cmd_cancel(args) -> int:
    from . import runner

    return _finish(runner.cancel(args.run_id, args.runs_dir), args.json)


def _cmd_runs(args) -> int:
    from . import runner

    rows = runner.list_runs(args.runs_dir)
    if args.json:
        _emit(rows)
    elif not rows:
        print(f"no runs in {runner.runs_dir(args.runs_dir)}")
    else:
        for r in rows:
            print(f"{r['run_id']:<56} {r['state']:<10} {r['events_done']}/{r['events_requested']} events")
    return 0


def _cmd_doctor(args) -> int:
    from . import runner

    info = runner.geant4_status()
    if args.json:
        _emit(info)
        return 0
    yes = lambda ok: "yes" if ok else "NO"  # noqa: E731
    print(f"g4spec {info['g4spec']}, Python {info['python']}")
    print(f"geant4-pybind: {info['geant4_pybind'] or 'not installed'}   (reference tables from {info['tables_from']})")
    print(f"validate / compile GDML : {yes(True)}")
    print(f"scan (transport only)   : {yes(info['can_scan'])}")
    print(f"run (full physics)      : {yes(info['can_run_physics'])}")
    data = info["data"]
    if not info["can_run_physics"]:
        print(f"  reason: {data.get('reason')}")
        print(f"  hint:   {data.get('hint')}")
    else:
        print(f"  datasets: {data.get('location')}")
    print(f"runs directory: {info['runs_dir']}")
    return 0


def _cmd_setup_data(args) -> int:
    from . import runner

    print("Downloading Geant4 physics datasets with geant4-pybind (roughly 1 GB; a few GB on disk)...")
    result = runner.setup_data(on_line=print)
    if result["ok"]:
        print(f"done: datasets in {result['location']}")
        return 0
    print(f"\nfailed: {result['reason']}\n  hint: {result.get('hint', '')}", file=sys.stderr)
    return 1


def _cmd_mcp(args) -> int:
    from .mcp_server import main as serve

    serve()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="g4spec", description="Declarative, validated Geant4 simulations. Start with `g4spec guide`.")
    parser.add_argument("--version", action="version", version=f"g4spec {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add(name: str, func, help_: str, json_flag: bool = True) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_, description=help_)
        p.set_defaults(func=func)
        if json_flag:
            p.add_argument("--json", action="store_true", help="machine-readable output")
        return p

    def add_runs_dir(p) -> None:
        p.add_argument("--runs-dir", help="where run directories live (default: ./g4spec_runs or $G4SPEC_RUNS_DIR)")

    add("guide", _cmd_guide, "print the spec authoring guide", json_flag=False)
    add("schema", _cmd_schema, "print the JSON Schema of the spec", json_flag=False)
    p = add("examples", _cmd_examples, "list example specs, or print one")
    p.add_argument("name", nargs="?")
    p.add_argument("-o", "--output", help="write the example to this file")
    p = add("materials", _cmd_materials, "search Geant4's NIST materials")
    p.add_argument("query", nargs="?", help="name, alias or keyword, e.g. lead, scintillator, PbWO4")
    p.add_argument("--limit", type=int, default=15)
    p = add("validate", _cmd_validate, "check a spec without running Geant4")
    p.add_argument("spec", help="spec file (.yaml/.json), or - for stdin")
    p = add("compile", _cmd_compile, "validate a spec and write GDML")
    p.add_argument("spec")
    p.add_argument("-o", "--output", default="geometry.gdml")

    p = add("scan", _cmd_scan, "transport-only pass: path length, X0 and interaction lengths per volume")
    p.add_argument("spec")
    p.add_argument("--events", type=int, help="rays to shoot (default: 1, or up to 1000 if the source has a spread)")
    p.add_argument("--seed", type=int)
    p.add_argument("--force", action="store_true", help="rerun even if an identical run is cached")
    p.add_argument("--allow-overlaps", action="store_true", help="escape hatch: run despite overlap errors")
    add_runs_dir(p)

    p = add("run", _cmd_run, "full-physics simulation: energy deposit per event in the sensitive volumes")
    p.add_argument("spec")
    p.add_argument("--events", type=int, help="override run.events")
    p.add_argument("--seed", type=int, help="override run.seed")
    p.add_argument("--max-seconds", type=float, help="stop cleanly once the event loop has used this much time")
    p.add_argument("--wait", type=float, default=None, help="wait at most this many seconds, then return the progress")
    p.add_argument("--no-wait", action="store_true", help="start the run and return immediately")
    p.add_argument("--no-cells", action="store_true", help="do not write the per-copy table cells.parquet")
    p.add_argument("--force", action="store_true", help="rerun even if an identical run is cached")
    p.add_argument("--allow-overlaps", action="store_true", help="escape hatch: run despite overlap errors")
    add_runs_dir(p)

    p = add("status", _cmd_status, "state, progress or result of a run")
    p.add_argument("run_id")
    p.add_argument("--wait", type=float, help="wait up to this many seconds for the run to finish")
    add_runs_dir(p)
    p = add("cancel", _cmd_cancel, "stop a run after the current event; completed events are kept")
    p.add_argument("run_id")
    add_runs_dir(p)
    p = add("runs", _cmd_runs, "list runs")
    add_runs_dir(p)
    add("doctor", _cmd_doctor, "show what this installation can do")
    add("setup-data", _cmd_setup_data, "download the Geant4 physics datasets (needed for `run`)", json_flag=False)
    add("mcp", _cmd_mcp, "start the MCP server on stdio", json_flag=False)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
