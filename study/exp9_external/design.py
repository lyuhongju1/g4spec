"""Exp 9 design: draw the table-based tasks with a fixed seed and compute their answer keys from NIST data.

Usage: design.py            -> writes candidates.json (ordered candidate lists per family, with NIST keys)

Families (see PREREGISTRATION_E.md):
  F1 proton distal 80% depth          key: PSTAR projected range / Geant4 density
  F2 alpha distal 80% depth           key: ASTAR projected range / Geant4 density
  F3 mean energy deposited in a layer key: E - E_out, E_out from the PSTAR/ASTAR CSDA range table
  F4 photon interaction probability   key: 1 - exp(-mu t), mu = XCOM total attenuation without coherent scattering
Draw rule: candidate grids are fixed below; each family's candidates are shuffled with its own seed and taken in that
order, skipping a candidate whose material was already used in the family. A candidate is excluded (and the next one
taken) only by the calibration rule in calibrate.py, applied before any agent run.
"""
import json, math, pathlib, random, re, subprocess, time

HERE = pathlib.Path(__file__).parent
NIST = HERE / "nist"; NIST.mkdir(exist_ok=True)
SEED = 20261211

DENS = {l.split()[0]: float(l.split()[1]) for l in (HERE / "g4_densities.txt").read_text().splitlines() if l.strip()}

# Geant4 name -> STAR material number
STAR = {"G4_WATER": 276, "G4_Al": 13, "G4_Si": 14, "G4_Ti": 22, "G4_Fe": 26, "G4_Cu": 29, "G4_Ge": 32, "G4_Ag": 47,
        "G4_W": 74, "G4_Au": 79, "G4_Pb": 82, "G4_A-150_TISSUE": 99, "G4_AIR": 104, "G4_BONE_COMPACT_ICRU": 119,
        "G4_CESIUM_IODIDE": 141, "G4_KAPTON": 179, "G4_LITHIUM_FLUORIDE": 185, "G4_MUSCLE_SKELETAL_ICRP": 201,
        "G4_PLASTIC_SC_VINYLTOLUENE": 216, "G4_POLYETHYLENE": 221, "G4_MYLAR": 222, "G4_PLEXIGLASS": 223,
        "G4_POLYSTYRENE": 226, "G4_SODIUM_IODIDE": 252}
# Geant4 name -> XCOM query (element Z, or compound formula)
XCOM = {"G4_C": ("Z", 6), "G4_Al": ("Z", 13), "G4_Si": ("Z", 14), "G4_Fe": ("Z", 26), "G4_Cu": ("Z", 29),
        "G4_Ge": ("Z", 32), "G4_Mo": ("Z", 42), "G4_Ag": ("Z", 47), "G4_Sn": ("Z", 50), "G4_W": ("Z", 74),
        "G4_Au": ("Z", 79), "G4_Pb": ("Z", 82), "G4_WATER": ("F", "H2O"), "G4_SODIUM_IODIDE": ("F", "NaI"),
        "G4_CESIUM_IODIDE": ("F", "CsI"), "G4_SILICON_DIOXIDE": ("F", "SiO2"), "G4_CALCIUM_FLUORIDE": ("F", "CaF2")}

GRID = {
    "F1": {"materials": ["G4_WATER", "G4_Al", "G4_Cu", "G4_Pb", "G4_Si", "G4_POLYSTYRENE", "G4_PLEXIGLASS",
                         "G4_BONE_COMPACT_ICRU", "G4_W", "G4_Fe", "G4_Ti", "G4_POLYETHYLENE", "G4_LITHIUM_FLUORIDE",
                         "G4_SODIUM_IODIDE", "G4_A-150_TISSUE", "G4_MUSCLE_SKELETAL_ICRP", "G4_KAPTON", "G4_Au",
                         "G4_Ag", "G4_Ge"],
           "energies_MeV": [10, 15, 20, 30, 50, 70, 100, 150, 200]},
    "F2": {"materials": ["G4_Si", "G4_Al", "G4_WATER", "G4_Au", "G4_MYLAR", "G4_KAPTON", "G4_Cu", "G4_POLYSTYRENE",
                         "G4_Ge", "G4_AIR", "G4_LITHIUM_FLUORIDE", "G4_CESIUM_IODIDE"],
           "energies_MeV": [3, 4, 5, 6, 8, 10, 15, 20, 30]},
    "F3": {"materials": ["G4_Si", "G4_MYLAR", "G4_Al", "G4_WATER", "G4_PLASTIC_SC_VINYLTOLUENE", "G4_CESIUM_IODIDE",
                         "G4_Au", "G4_KAPTON", "G4_Ge", "G4_Cu", "G4_SODIUM_IODIDE", "G4_POLYSTYRENE"],
           "particles": {"proton": [3, 5, 8, 10, 15, 20, 30], "alpha": [4, 5, 6, 8, 10, 15, 20]},
           "fractions": [0.25, 0.5, 0.75]},
    "F4": {"materials": list(XCOM),
           "energies_MeV": [0.05, 0.08, 0.1, 0.15, 0.2, 0.3, 0.5, 0.662, 1.0, 1.25, 2.0, 3.0, 5.0, 10.0],
           "probabilities": [0.3, 0.5, 0.7]},
}


def _post(url: str, data: str, path: pathlib.Path) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8", errors="replace")
    for attempt in range(4):
        p = subprocess.run(["curl", "-s", "-m", "90", "--data", data, url], capture_output=True)
        txt = p.stdout.decode("utf-8", errors="replace")
        if p.returncode == 0 and re.search(r"\d\.\d{3}E[+-]\d\d", txt):
            path.write_text(txt, encoding="utf-8"); time.sleep(1.0)
            return txt
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"NIST query failed: {url} {data}")


def star_table(prog: str, matno: int) -> list[tuple]:
    """Full default table: rows (T, S_el, S_nuc, S_tot, R_csda, R_proj, detour); T in MeV, R in g/cm2."""
    txt = _post("https://physics.nist.gov/cgi-bin/Star/ap_table-t.pl", f"prog={prog}&matno={matno:03d}&ShowDefault=on",
                NIST / f"{prog.lower()}_{matno:03d}.txt")
    rows = []
    for m in re.finditer(r"(\d\.\d{3}E[+-]\d\d)\s+(\d\.\d{3}E[+-]\d\d)\s+(\d\.\d{3}E[+-]\d\d)\s+(\d\.\d{3}E[+-]\d\d)"
                         r"\s+(\d\.\d{3}E[+-]\d\d)\s+(\d\.\d{3}E[+-]\d\d)\s+(\d\.\d{3,4})", txt):
        rows.append(tuple(float(x) for x in m.groups()))
    assert len(rows) > 50, (prog, matno, len(rows))
    return rows


def loglog(x, xs, ys):
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            t = (math.log(x) - math.log(xs[i])) / (math.log(xs[i + 1]) - math.log(xs[i]))
            return math.exp(math.log(ys[i]) + t * (math.log(ys[i + 1]) - math.log(ys[i])))
    raise ValueError(f"{x} outside table")


def xcom_mu(mat: str, energies: list[float]) -> dict:
    """mass attenuation coefficient without coherent scattering, cm2/g, at the given energies (MeV)."""
    kind, q = XCOM[mat]
    en = "%0D%0A".join(f"{e:g}" for e in energies)
    if kind == "Z":
        url, data = "https://physics.nist.gov/cgi-bin/Xcom/xcom3_1", f"ZNum={q}"
    else:
        url, data = "https://physics.nist.gov/cgi-bin/Xcom/xcom3_2", f"Formula={q}"
    data += f"&OutOpt=PIC&Graph0=on&NumAdd=1&Energies={en}&WindowXmin=0.001&WindowXmax=100000&ResizeFlag=on"
    txt = _post(url, data, NIST / f"xcom_{mat}.html")
    out = {}
    for line in re.sub(r"<[^>]*>", " ", txt).splitlines():
        v = [float(x) for x in re.findall(r"\d\.\d{3}E[+-]\d\d", line)]
        if len(v) != 8:
            continue
        out[round(v[0], 6)] = {"coh": v[1], "incoh": v[2], "photo": v[3], "pair_n": v[4], "pair_e": v[5],
                               "tot": v[6], "tot_nocoh": v[7]}
    for e in energies:
        assert round(e, 6) in out, (mat, e, sorted(out))
    return out


def nice(x: float, sig: int = 2) -> float:
    return float(f"{x:.{sig}g}")


def fmt_len(cm: float) -> str:
    """A length as a short string with a sensible unit (the value is already rounded)."""
    if cm >= 1:
        return f"{cm:g} cm"
    if cm >= 0.1:
        return f"{cm * 10:g} mm"
    return f"{cm * 1e4:g} um"


def draw(family: str, items: list, seed_offset: int) -> list:
    rng = random.Random(SEED + seed_offset); items = list(items); rng.shuffle(items)
    return items


def main():
    cand = {}
    # F1, F2: distal 80% depth
    for fam, prog, off in (("F1", "PSTAR", 1), ("F2", "ASTAR", 2)):
        g = GRID[fam]; pool = draw(fam, [(m, e) for m in g["materials"] for e in g["energies_MeV"]], off)
        out, used = [], set()
        for mat, e in pool:
            if mat in used:
                continue
            used.add(mat)
            rows = star_table(prog, STAR[mat]); T = [r[0] for r in rows]
            rp = loglog(e, T, [r[5] for r in rows]); rc = loglog(e, T, [r[4] for r in rows])
            depth = rp / DENS[mat]
            out.append({"family": fam, "material": mat, "particle": "proton" if fam == "F1" else "alpha", "energy_MeV": e,
                        "key_cm": depth, "csda_cm": rc / DENS[mat], "proj_gcm2": rp, "density": DENS[mat]})
        cand[fam] = out
    # F3: energy deposited in a layer
    g = GRID["F3"]
    pool = draw("F3", [(m, p, e, f) for m in g["materials"] for p, es in g["particles"].items() for e in es
                       for f in g["fractions"]], 3)
    out, used = [], set()
    for mat, part, e, f in pool:
        if mat in used:
            continue
        used.add(mat)
        rows = star_table("PSTAR" if part == "proton" else "ASTAR", STAR[mat]); T = [r[0] for r in rows]
        Rc = [r[4] for r in rows]
        r0 = loglog(e, T, Rc) / DENS[mat]               # cm
        t = nice(f * r0)                                # rounded thickness, cm
        r_out = (r0 - t) * DENS[mat]                    # g/cm2 left after the layer
        e_out = loglog(r_out, Rc, T)
        out.append({"family": "F3", "material": mat, "particle": part, "energy_MeV": e, "fraction": f,
                    "thickness_cm": t, "thickness_str": fmt_len(t), "key_MeV": e - e_out, "csda_cm": r0,
                    "density": DENS[mat]})
    cand["F3"] = out
    # F4: photon interaction probability
    g = GRID["F4"]
    pool = draw("F4", [(m, e, p) for m in g["materials"] for e in g["energies_MeV"] for p in g["probabilities"]], 4)
    mus = {m: xcom_mu(m, g["energies_MeV"]) for m in g["materials"]}
    out, used = [], set()
    for mat, e, p in pool:
        if mat in used:
            continue
        used.add(mat)
        mu = mus[mat][round(e, 6)]["tot_nocoh"] * DENS[mat]          # 1/cm
        t = nice(-math.log(1 - p) / mu)
        out.append({"family": "F4", "material": mat, "energy_MeV": e, "target_p": p, "thickness_cm": t,
                    "thickness_str": fmt_len(t), "mu_nocoh_cm2g": mus[mat][round(e, 6)]["tot_nocoh"],
                    "coh_cm2g": mus[mat][round(e, 6)]["coh"], "key_pct": 100 * (1 - math.exp(-mu * t)),
                    "density": DENS[mat]})
    cand["F4"] = out
    (HERE / "candidates.json").write_text(json.dumps(cand, indent=1))
    for fam, lst in cand.items():
        print(fam, len(lst))
        for c in lst[:12]:
            print("  ", {k: (round(v, 5) if isinstance(v, float) else v) for k, v in c.items()})


if __name__ == "__main__":
    main()
