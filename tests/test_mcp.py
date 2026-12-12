"""End-to-end over the Model Context Protocol: a client launches `g4spec.mcp_server` on stdio
and drives it the way an agent would."""
import asyncio
import json
import os
import sys

import pytest

mcp = pytest.importorskip("mcp")
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

from conftest import CALO  # noqa: E402


def payload(result):
    """Tool result as plain data, for both generations of the MCP SDK."""
    structured = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    if structured is not None:
        return structured["result"] if set(structured) == {"result"} else structured
    text = "".join(getattr(block, "text", "") for block in result.content)
    try:
        return json.loads(text)
    except ValueError:
        return text


def session_run(script, runs_dir):
    async def main():
        env = {**os.environ, "G4SPEC_RUNS_DIR": str(runs_dir)}
        params = StdioServerParameters(command=sys.executable, args=["-m", "g4spec.mcp_server"], env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await script(session)

    return asyncio.run(asyncio.wait_for(main(), 240))


def test_tools_are_described(tmp_path):
    async def script(session):
        return (await session.list_tools()).tools

    tools = {t.name: t for t in session_run(script, tmp_path)}
    assert set(tools) == {"guide", "list_examples", "get_example", "search_materials", "validate_spec", "compile_gdml",
                          "scan_geometry", "run_simulation", "get_run", "cancel_run", "list_runs", "environment"}
    for tool in tools.values():
        assert len(tool.description) > 60, tool.name                 # an agent chooses tools by description
    run_tool = tools["run_simulation"]
    schema = run_tool.input_schema if hasattr(run_tool, "input_schema") else run_tool.inputSchema
    assert set(schema["properties"]) == {"spec", "events", "seed", "max_seconds", "wait_seconds"}
    assert schema["required"] == ["spec"]


def test_agent_workflow_without_geant4(tmp_path):
    """Learn the format, make the usual mistakes, read the hints, fix them, compile."""
    async def script(session):
        out = {}
        out["guide"] = payload(await session.call_tool("guide", {}))
        out["examples"] = payload(await session.call_tool("list_examples", {}))
        out["materials"] = payload(await session.call_tool("search_materials", {"query": "lead"}))
        draft = {"world": {"material": "air", "size": ["1 m", "1 m", "1 m"]},
                 "volumes": [{"name": "plate", "shape": {"type": "box", "size": ["20 cm", "20 cm", 5]}, "material": "lead",
                              "sensitive": True}],
                 "source": {"particle": "electron", "energy": "1 GeV", "position": [0, 0, "-10 cm"]}}
        out["first"] = payload(await session.call_tool("validate_spec", {"spec": draft}))
        draft["world"]["material"] = "G4_AIR"
        draft["volumes"][0].update(material="G4_Pb")
        draft["volumes"][0]["shape"]["size"][2] = "5 mm"
        draft["source"]["particle"] = "e-"
        out["second"] = payload(await session.call_tool("validate_spec", {"spec": draft}))
        out["gdml"] = payload(await session.call_tool("compile_gdml", {"spec": draft}))
        out["yaml"] = payload(await session.call_tool("validate_spec", {"spec": CALO}))      # YAML text works too
        out["bad_example"] = payload(await session.call_tool("get_example", {"name": "nope"}))
        out["unknown_run"] = payload(await session.call_tool("get_run", {"run_id": "nope"}))
        return out

    out = session_run(script, tmp_path)
    assert "full lengths" in out["guide"] and len(out["examples"]) == 4 and out["materials"][0]["name"] == "G4_Pb"
    first = out["first"]
    assert first["ok"] is False and first["n_errors"] == 4
    fixes = " ".join(i.get("hint", "") for i in first["issues"])
    assert "'5 mm'" in fixes and "G4_AIR" in fixes and "G4_Pb" in fixes and "'e-'" in fixes     # every fix is in a hint
    assert out["second"]["ok"] is True and out["second"]["summary"]["beam_axis"]["total_x0"] == pytest.approx(0.891, abs=2e-3)
    assert out["gdml"]["ok"] and out["gdml"]["gdml"].startswith("<?xml") and len(out["gdml"]["gdml_sha256"]) == 64
    assert out["yaml"]["ok"] and "Available:" in out["bad_example"]
    assert out["unknown_run"]["error"]["code"] == "RUN_NOT_FOUND"


@pytest.mark.geant4
def test_agent_workflow_with_geant4(tmp_path):
    async def script(session):
        out = {}
        out["env"] = payload(await session.call_tool("environment", {}))
        text = payload(await session.call_tool("get_example", {"name": "sampling_calorimeter"}))
        out["scan"] = payload(await session.call_tool("scan_geometry", {"spec": text}))
        out["runs"] = payload(await session.call_tool("list_runs", {}))
        out["get"] = payload(await session.call_tool("get_run", {"run_id": out["scan"]["run_id"]}))
        out["overlap"] = payload(await session.call_tool("scan_geometry", {"spec": text.replace("[0, 0, 4 mm]", "[0, 0, 3 mm]")}))
        out["run"] = payload(await session.call_tool("run_simulation", {"spec": text, "events": 5, "wait_seconds": 120}))
        return out

    out = session_run(script, tmp_path)
    assert out["env"]["can_scan"] is True
    scan = out["scan"]
    assert scan["state"] == "completed" and scan["summary"]["total"]["x0"]["mean"] == pytest.approx(18.3, abs=0.05)
    assert scan["summary"]["geant4_overlap_check"]["n_overlapping"] == 0
    assert out["runs"][0]["run_id"] == scan["run_id"] and out["get"]["summary"] == scan["summary"]
    assert out["overlap"]["state"] == "invalid" and out["overlap"]["issues"][0]["code"] == "VOLUME_OVERLAP"
    run = out["run"]
    if out["env"]["can_run_physics"]:
        assert run["state"] == "completed" and run["summary"]["events"] == 5
    else:   # no datasets on this machine: the refusal must say why and how to fix it
        assert run["state"] == "blocked" and run["error"]["code"] == "GEANT4_DATA_MISSING" and run["error"]["hint"]
