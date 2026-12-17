"""Pre-run validation: everything that can be checked before spending CPU on Geant4.

``validate(spec)`` returns a :class:`Report` with structured issues (errors block a
run, warnings and infos do not) and a summary of what the geometry actually contains:
bounds, masses, and what the beam axis passes through.
"""
from __future__ import annotations

import difflib
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import materials as M
from . import spec as S
from .geometry import TOL, WORLD, BoxSolid, GeometryModel, Placement, deepest_common_point
from .issues import Issue, error, has_errors, info, warning

__all__ = ["Report", "validate", "PARTICLE_ALIASES"]

MAX_SAMPLED_PAIRS = 4000        # sampled (non box-box) overlap tests per parent volume
MAX_REFINED_PAIRS = 1000        # near-contact curved pairs refined by local search, per parent volume
MAX_REFINED_COPIES = 20         # copies per volume refined by local search in the containment check
MAX_CANDIDATE_PAIRS = 3_000_000  # broad-phase pairs per parent volume
MAX_REPORTED_SEGMENTS = 60

PARTICLE_ALIASES = {
    "electron": "e-", "e": "e-", "positron": "e+", "muon": "mu-", "mu": "mu-", "antimuon": "mu+", "muon-": "mu-",
    "muon+": "mu+", "photon": "gamma", "g": "gamma", "pion": "pi-", "pi": "pi-", "pion+": "pi+", "pion-": "pi-",
    "pion0": "pi0", "kaon": "kaon-", "k+": "kaon+", "k-": "kaon-", "k0l": "kaon0L", "k0s": "kaon0S", "kl": "kaon0L",
    "ks": "kaon0S", "p": "proton", "p+": "proton", "n": "neutron", "antiproton": "anti_proton", "pbar": "anti_proton",
    "antineutron": "anti_neutron", "nbar": "anti_neutron", "a": "alpha", "he4": "alpha", "d": "deuteron",
    "t": "triton", "he3": "He3", "tau": "tau-", "nu": "nu_e", "neutrino": "nu_e", "optical": "opticalphoton",
    "x-ray": "gamma", "xray": "gamma",
}


@dataclass
class Report:
    """Result of :func:`validate`."""

    issues: list[Issue] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    spec: S.Spec | None = None

    @property
    def ok(self) -> bool:
        return self.spec is not None and not has_errors(self.issues)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "n_errors": len(self.errors),
            "n_warnings": len(self.warnings),
            "issues": [i.to_dict() for i in self.issues],
            "summary": self.summary,
        }

    def format(self) -> str:
        """Human-readable report."""
        lines: list[str] = []
        s = self.summary
        if s:
            lines.append(f"spec '{s.get('name', '?')}'  hash {s.get('spec_hash', '')[:12]}")
            w = s.get("world")
            if w:
                lines.append(f"world: {_fmt_vec(w['size_mm'])} mm of {w['material']}")
            for v in s.get("volumes", []):
                b = v.get("bounds_mm")
                span = (f"  x[{b['min'][0]:g}, {b['max'][0]:g}] y[{b['min'][1]:g}, {b['max'][1]:g}] "
                        f"z[{b['min'][2]:g}, {b['max'][2]:g}] mm") if b else ""
                flag = "  SENSITIVE" if v["sensitive"] else ""
                lines.append(f"  {v['name']:<18} {v['shape']:<7} {v['material']:<22} x{v['instances']:<6}"
                             f" {v['mass_kg']:10.4g} kg{flag}\n      in {v['parent']}{span}")
            if "total_mass_kg" in s:
                lines.append(f"total mass (without world): {s['total_mass_kg']:.4g} kg")
            beam = s.get("beam_axis")
            if beam:
                lines.append(f"beam axis: {beam['total_x0']:.3g} X0, {beam['total_lambda_int']:.3g} lambda_int "
                             f"over {beam['path_mm']:.4g} mm before leaving the world")
                for row in beam["by_volume"]:
                    lines.append(f"  {row['volume']:<18} {row['length_mm']:10.4g} mm  {row['x0']:8.3g} X0  "
                                 f"{row['lambda_int']:8.3g} lambda  ({row['crossings']} crossings)")
        if self.issues:
            lines.append("")
            lines += [i.format() for i in self.issues]
        lines.append("")
        lines.append(f"{'OK' if self.ok else 'INVALID'}: {len(self.errors)} error(s), {len(self.warnings)} warning(s)")
        return "\n".join(lines)


def _fmt_vec(v) -> str:
    return " x ".join(f"{x:g}" for x in v)


def _mm(x: float) -> str:
    return f"{x:.6g} mm"


# --------------------------------------------------------------------------- structure
def _check_structure(spec: S.Spec) -> list[Issue]:
    issues: list[Issue] = []
    seen: dict[str, int] = {}
    names = [v.name for v in spec.volumes]
    for i, v in enumerate(spec.volumes):
        path = f"volumes[{i}]"
        if v.name == WORLD:
            issues.append(error("VOLUME_NAME_RESERVED", path + ".name", "'world' is reserved for the world volume",
                                "Rename this volume; the world is defined by the top-level 'world' section."))
        elif v.name in seen:
            issues.append(error("VOLUME_NAME_DUPLICATE", path + ".name",
                                f"volume name '{v.name}' is already used by volumes[{seen[v.name]}]",
                                "Give every volume a unique name. To place the same shape many times use 'repeat'."))
        else:
            seen[v.name] = i
        if v.parent == v.name:
            issues.append(error("PARENT_SELF", path + ".parent", f"volume '{v.name}' cannot be its own parent"))
        elif v.parent != WORLD and v.parent not in names:
            close = difflib.get_close_matches(v.parent, names + [WORLD], n=1, cutoff=0.6)
            issues.append(error("PARENT_UNKNOWN", path + ".parent", f"parent '{v.parent}' is not a volume in this spec",
                                (f"Did you mean '{close[0]}'? " if close else "") + "Use 'world' or the name of another volume."))
    if issues:
        return issues
    parent = {v.name: v.parent for v in spec.volumes}
    for i, v in enumerate(spec.volumes):
        chain, cur = [v.name], v.parent
        while cur != WORLD:
            if cur in chain:
                issues.append(error("PARENT_CYCLE", f"volumes[{i}].parent",
                                    f"parent chain loops: {' -> '.join(chain + [cur])}",
                                    "Every volume must reach 'world' by following parents."))
                break
            chain.append(cur)
            cur = parent[cur]
    return issues


# --------------------------------------------------------------------------- containment
def _check_containment(model: GeometryModel) -> list[Issue]:
    issues: list[Issue] = []
    rng = np.random.default_rng(20240607)
    for name, pl in model.placements.items():
        if pl.parent is None:
            continue
        parent = model.placements[pl.parent]
        pts = pl.solid.hull_points()
        if not parent.solid.convex:
            pts = np.vstack([pts, pl.solid.surface_points(1500, rng)])
        rotated = pts @ pl.rotation.T
        step = max(1, 1_500_000 // len(rotated))
        worst, worst_copy, worst_point, n_bad = -math.inf, -1, None, 0
        all_copies = np.empty(pl.n_copies)
        for start in range(0, pl.n_copies, step):
            t = pl.translations[start:start + step]
            cloud = rotated[None, :, :] + t[:, None, :]
            sd = parent.solid.sdf(cloud)
            per_copy = sd.max(axis=1)
            all_copies[start:start + step] = per_copy
            n_bad += int((per_copy > TOL).sum())
            k = int(per_copy.argmax())
            if per_copy[k] > worst:
                worst, worst_copy = float(per_copy[k]), start + k
                worst_point = cloud[k, int(sd[k].argmax())]
        if worst <= TOL and (not isinstance(pl.solid, BoxSolid) or not parent.solid.convex):
            # Points sampled on a curved surface can miss a shallow protrusion between them: search
            # for a point inside the volume and outside its parent, for the copies nearest the wall.
            scale = min(pl.solid.min_dimension(), parent.solid.min_dimension())
            near = np.nonzero(all_copies > -0.25 * scale)[0]
            for c in near[np.argsort(-all_copies[near])][:MAX_REFINED_COPIES]:
                t = pl.translations[c]

                def child_sdf(p, t=t):
                    return pl.solid.sdf((p - t) @ pl.rotation)

                cloud = rotated + t
                starts = cloud[np.argsort(-parent.solid.sdf(cloud))[:3]]
                value, point = deepest_common_point(child_sdf, lambda p: -parent.solid.sdf(p), starts, step_scale(scale))
                if -2.0 * value > TOL:
                    n_bad += 1
                    if -2.0 * value > worst:
                        worst, worst_copy, worst_point = -2.0 * value, int(c), point
            if worst <= TOL and len(near) > MAX_REFINED_COPIES:
                issues.append(warning(
                    "CONTAINMENT_CHECK_TRUNCATED", f"volumes[{pl.index}]",
                    f"{len(near)} copies of '{pl.name}' lie near the wall of '{pl.parent}'; the search for shallow "
                    f"protrusions refined only the {MAX_REFINED_COPIES} nearest, and the others were checked by "
                    f"surface samples only",
                    "A protrusion shallower than the spacing of the surface samples could go unreported for the "
                    "remaining copies."))
        if worst <= TOL:
            continue
        path = f"volumes[{pl.index}]"
        copy_text = f" (copy {worst_copy} of {pl.n_copies})" if pl.n_copies > 1 else ""
        where, fix = "", ""
        if isinstance(parent.solid, BoxSolid):
            excess = np.abs(worst_point) - parent.solid.h
            sides = [f"{'+' if worst_point[a] > 0 else '-'}{'xyz'[a]}" for a in range(3) if excess[a] > TOL]
            a = int(excess.argmax())
            edge = math.copysign(parent.solid.h[a], worst_point[a])
            where = (f" on the {', '.join(sides)} side: it reaches {'xyz'[a]} = {_mm(worst_point[a])} "
                     f"but '{pl.parent}' ends at {'xyz'[a]} = {_mm(edge)}")
            shift = -math.copysign(excess[a], worst_point[a])
            fix = f"Shift it by {shift:+.6g} mm along {'xyz'[a]}, make it smaller, or enlarge '{pl.parent}'."
            if pl.n_copies > 1 and n_bad < pl.n_copies:
                fix = (f"{pl.n_copies - n_bad} of the {pl.n_copies} copies fit inside '{pl.parent}'. Reduce repeat.count or "
                       f"repeat.pitch, move the stack (position, anchor), or enlarge '{pl.parent}'.")
        else:
            fix = f"Move or shrink '{name}', or enlarge '{pl.parent}'. Positions are relative to the parent's centre."
        many = f" {n_bad} copies stick out." if n_bad > 1 else ""
        issues.append(error(
            "VOLUME_OUTSIDE_PARENT", path,
            f"'{name}'{copy_text} sticks out of its parent '{pl.parent}' by {_mm(worst)}{where}.{many}", fix,
            volume=name, parent=pl.parent, protrusion_mm=round(worst, 9), copies_affected=n_bad, worst_copy=worst_copy))
    return issues


# --------------------------------------------------------------------------- overlaps
def _broad_phase(centers: np.ndarray, halves: np.ndarray) -> tuple[np.ndarray, np.ndarray, bool]:
    """Index pairs (i < j) whose axis-aligned boxes overlap by more than TOL."""
    k = len(centers)
    lo, hi = centers - halves, centers + halves
    spread = (centers.max(axis=0) - centers.min(axis=0)) / np.maximum(halves.mean(axis=0), 1e-9)
    axis = int(np.argmax(spread))
    order = np.argsort(lo[:, axis], kind="stable")
    lo_s, hi_s = lo[order], hi[order]
    ends = np.searchsorted(lo_s[:, axis], hi_s[:, axis] - TOL, side="left")
    counts = np.maximum(ends - np.arange(k) - 1, 0)
    out_i, out_j, done, truncated = [], [], 0, False
    start = 0
    while start < k:
        stop, budget = start, 0
        while stop < k and (budget + counts[stop] <= 2_000_000 or stop == start):
            budget += counts[stop]
            stop += 1
        c = counts[start:stop]
        if c.sum():
            ii = np.repeat(np.arange(start, stop), c)
            jj = ii + 1 + (np.arange(c.sum()) - np.repeat(np.cumsum(c) - c, c))
            keep = np.all((lo_s[ii] < hi_s[jj] - TOL) & (lo_s[jj] < hi_s[ii] - TOL), axis=1)
            out_i.append(order[ii[keep]])
            out_j.append(order[jj[keep]])
            done += int(c.sum())
        start = stop
        if done > MAX_CANDIDATE_PAIRS:
            truncated = start < k
            break
    if not out_i:
        return np.empty(0, dtype=int), np.empty(0, dtype=int), truncated
    return np.concatenate(out_i), np.concatenate(out_j), truncated


def _sat_penetration(ca, ra, ha, cb, rb, hb) -> float:
    """Penetration depth of two oriented boxes (<= 0 when separated)."""
    axes = [ra[:, i] for i in range(3)] + [rb[:, i] for i in range(3)]
    for i in range(3):
        for j in range(3):
            cross = np.cross(ra[:, i], rb[:, j])
            norm = np.linalg.norm(cross)
            if norm > 1e-9:
                axes.append(cross / norm)
    delta = cb - ca
    best = math.inf
    for axis in axes:
        reach_a = float(np.abs(axis @ ra) @ ha)
        reach_b = float(np.abs(axis @ rb) @ hb)
        best = min(best, reach_a + reach_b - abs(float(axis @ delta)))
        if best <= 0:
            return best
    return best


def _check_overlaps(model: GeometryModel) -> list[Issue]:
    issues: list[Issue] = []
    rng = np.random.default_rng(20240608)
    surface_cache: dict[str, np.ndarray] = {}

    def surface(name: str) -> np.ndarray:
        if name not in surface_cache:
            pl = model.placements[name]
            surface_cache[name] = np.vstack([pl.solid.hull_points(), pl.solid.surface_points(1200, rng)])
        return surface_cache[name]

    for parent_name, parent in model.placements.items():
        kids = [model.placements[c] for c in parent.children]
        total = sum(k.n_copies for k in kids)
        if total < 2:
            continue
        centers = np.vstack([k.translations for k in kids])
        halves = np.vstack([np.tile(k.bounding_half_extent(), (k.n_copies, 1)) for k in kids])
        group = np.concatenate([np.full(k.n_copies, g) for g, k in enumerate(kids)])
        copy = np.concatenate([np.arange(k.n_copies) for k in kids])
        pi, pj, truncated = _broad_phase(centers, halves)
        if truncated:
            issues.append(warning(
                "OVERLAP_CHECK_TRUNCATED", "volumes",
                f"too many nearby placements inside '{parent_name}' to check every pair; only the first "
                f"{MAX_CANDIDATE_PAIRS:,} candidate pairs were tested",
                "This usually means many copies sit on top of each other. Check repeat.pitch."))
        if len(pi) == 0:
            continue
        ga, gb = group[pi], group[pj]
        swap = ga > gb
        pi, pj = np.where(swap, pj, pi), np.where(swap, pi, pj)
        ga, gb = group[pi], group[pj]
        sampled_left = MAX_SAMPLED_PAIRS
        sampling_truncated = False
        refine_left, refine_truncated = MAX_REFINED_PAIRS, False
        for a_idx, b_idx in sorted(set(zip(ga.tolist(), gb.tolist(), strict=True))):
            a, b = kids[a_idx], kids[b_idx]
            sel = (ga == a_idx) & (gb == b_idx)
            ci, cj = pi[sel], pj[sel]
            ca, cb = centers[ci], centers[cj]
            depth = np.full(len(ci), -math.inf)
            axis = np.full(len(ci), -1)
            enclosed = np.zeros(len(ci), dtype=int)  # 1: a inside b, 2: b inside a
            both_boxes = isinstance(a.solid, BoxSolid) and isinstance(b.solid, BoxSolid)
            # The shared-frame shortcut is exact only for identical rotations; any difference, however small,
            # goes to the separating-axis test (a 1e-5 rad tilt of a 2 m box already moves its end by 20 um).
            same_rotation = both_boxes and np.array_equal(a.rotation, b.rotation)
            if same_rotation:
                delta = np.abs((cb - ca) @ a.rotation)            # in the shared box frame
                gap = a.solid.h + b.solid.h - delta
                depth = gap.min(axis=1)
                axis = gap.argmin(axis=1)
                enclosed = np.where(np.all(delta + a.solid.h <= b.solid.h + TOL, axis=1), 1,
                                    np.where(np.all(delta + b.solid.h <= a.solid.h + TOL, axis=1), 2, 0))
            elif both_boxes:
                for n in range(len(ci)):
                    depth[n] = _sat_penetration(ca[n], a.rotation, a.solid.h, cb[n], b.rotation, b.solid.h)
            else:
                pts_a, pts_b = surface(a.name), surface(b.name)
                for n in range(len(ci)):
                    if sampled_left <= 0:
                        sampling_truncated = True
                        break
                    sampled_left -= 1
                    a_in_b = ((pts_a @ a.rotation.T + ca[n]) - cb[n]) @ b.rotation
                    b_in_a = ((pts_b @ b.rotation.T + cb[n]) - ca[n]) @ a.rotation
                    sd_ab, sd_ba = b.solid.sdf(a_in_b), a.solid.sdf(b_in_a)
                    depth[n] = max(float(-sd_ab.min()), float(-sd_ba.min()))
                    if sd_ab.max() <= TOL:
                        enclosed[n] = 1
                    elif sd_ba.max() <= TOL:
                        enclosed[n] = 2
                    if depth[n] <= TOL and refine_left > 0:
                        # Surface samples miss shallow contacts between sampled points. Search for the
                        # deepest point common to both solids, starting from the samples nearest contact.
                        refined = _refine_pair(a, b, ca[n], cb[n], a_in_b, sd_ab, pts_b, sd_ba)
                        if refined is not None:
                            refine_left -= 1
                            depth[n] = max(depth[n], refined)
                    elif depth[n] <= TOL:
                        refine_truncated = True
            if both_boxes and not same_rotation:
                for n in range(len(ci)):
                    if depth[n] > TOL:
                        hull_a = ((a.solid.hull_points() @ a.rotation.T + ca[n]) - cb[n]) @ b.rotation
                        hull_b = ((b.solid.hull_points() @ b.rotation.T + cb[n]) - ca[n]) @ a.rotation
                        if b.solid.sdf(hull_a).max() <= TOL:
                            enclosed[n] = 1
                        elif a.solid.sdf(hull_b).max() <= TOL:
                            enclosed[n] = 2
            bad = np.nonzero(depth > TOL)[0]
            if len(bad) == 0:
                continue
            w = bad[int(depth[bad].argmax())]
            issues.append(_overlap_issue(model, a, b, int(copy[ci[w]]), int(copy[cj[w]]), float(depth[w]),
                                         int(axis[w]), int(enclosed[w]), len(bad), ca[w], cb[w], parent_name,
                                         approximate=not both_boxes))
        if sampling_truncated:
            issues.append(warning(
                "OVERLAP_CHECK_TRUNCATED", "volumes",
                f"more than {MAX_SAMPLED_PAIRS} close pairs of curved volumes inside '{parent_name}'; the rest were not tested",
                "Geant4's own overlap check still runs before a simulation."))
        if refine_truncated:
            issues.append(warning(
                "OVERLAP_CHECK_TRUNCATED", "volumes",
                f"more than {MAX_REFINED_PAIRS} near-contact pairs of curved volumes inside '{parent_name}'; the rest "
                "were checked by surface sampling only, which can miss overlaps shallower than about 0.1 mm",
                "Geant4's own overlap check still runs before a simulation."))
    return issues


def _refine_pair(a: Placement, b: Placement, ca: np.ndarray, cb: np.ndarray, a_in_b: np.ndarray, sd_ab: np.ndarray,
                 pts_b: np.ndarray, sd_ba: np.ndarray) -> float | None:
    """Overlap depth of a near-contact pair of placements found by local search, or None if not near contact.

    Works in b's frame. The depth reported is twice the depth of the deepest common point,
    which equals the overlap depth for two touching convex surfaces.
    """
    def a_sdf(p_b):
        return a.solid.sdf(((p_b @ b.rotation.T + cb) - ca) @ a.rotation)

    cand = np.vstack([a_in_b, pts_b])
    f = np.maximum(np.concatenate([a_sdf(a_in_b), b.solid.sdf(pts_b)]), np.concatenate([sd_ab, sd_ba]))
    scale = min(a.solid.min_dimension(), b.solid.min_dimension())
    if f.min() > 0.25 * scale:      # clearly apart: nothing to refine
        return None
    starts = cand[np.argsort(f)[:3]]
    value, _ = deepest_common_point(b.solid.sdf, a_sdf, starts, step_scale(scale))
    return -2.0 * value


def step_scale(scale: float) -> float:
    return max(0.05 * scale, 1e-3)


def _overlap_issue(model, a: Placement, b: Placement, copy_a: int, copy_b: int, depth: float, axis: int,
                   enclosed: int, n_pairs: int, center_a, center_b, parent_name: str,
                   approximate: bool = False) -> Issue:
    def label(pl: Placement, c: int) -> str:
        return f"'{pl.name}'" + (f" copy {c}" if pl.n_copies > 1 else "")

    data = dict(volumes=[a.name, b.name], copies=[copy_a, copy_b], overlap_mm=round(depth, 9), pairs=n_pairs,
                parent=parent_name)
    along = f" along {'xyz'[axis]}" if axis >= 0 else ""
    more = f" ({n_pairs} overlapping pairs in total)" if n_pairs > 1 else ""
    by = "by at least " if approximate else "by "
    if a.name == b.name:
        hint = "Increase repeat.pitch or make the volume smaller."
        if axis >= 0 and a.pitch[axis] != 0:
            size = 2 * a.solid.h[axis]
            hint = (f"repeat.pitch along {'xyz'[axis]} is {_mm(abs(a.pitch[axis]))} but the volume is {_mm(size)} "
                    f"wide in that direction. Use a pitch of at least {_mm(size)}, or make the volume thinner.")
        return error("VOLUME_OVERLAP", f"volumes[{a.index}].repeat",
                     f"copies of '{a.name}' overlap each other: copy {copy_a} and copy {copy_b} {by}{_mm(depth)}{along}{more}.",
                     hint, **data)
    if enclosed:
        inner, outer, c_in, c_out = (a, b, center_a, center_b) if enclosed == 1 else (b, a, center_b, center_a)
        hint = (f"In Geant4 a volume placed inside another must be its daughter. Set parent: {outer.name} on "
                f"'{inner.name}' and give its position relative to the centre of '{outer.name}'")
        if inner.n_copies == 1 and outer.n_copies == 1:
            rel = (c_in - c_out) @ outer.rotation
            hint += f": position: [{', '.join(_mm(0.0 if abs(x) < 1e-9 else x) for x in rel)}]"
        return error("VOLUME_OVERLAP", f"volumes[{inner.index}].parent",
                     f"{label(inner, copy_a if inner is a else copy_b)} lies inside {label(outer, copy_b if inner is a else copy_a)}, "
                     f"but both have parent '{parent_name}', so they overlap{more}.", hint + ".", **data)
    hint = f"Separate them by {'more than' if approximate else 'at least'} {_mm(depth)}{along}"
    if axis >= 0:
        direction = 1.0 if center_b[axis] >= center_a[axis] else -1.0
        hint += f", e.g. shift '{b.name}' by {direction * depth:+.6g} mm in {'xyz'[axis]}"
    hint += ". If one is meant to sit inside the other, make it a daughter with 'parent'."
    return error("VOLUME_OVERLAP", f"volumes[{b.index}]",
                 f"{label(a, copy_a)} and {label(b, copy_b)} overlap {by}{_mm(depth)}{along}{more}.", hint, **data)


# --------------------------------------------------------------------------- everything else
def _check_dimensions(spec: S.Spec, model: GeometryModel) -> list[Issue]:
    issues: list[Issue] = []
    world_max = max(spec.world.size)
    if world_max > 1.0e6:
        issues.append(warning("UNIT_SUSPECT", "world.size", f"the world is {world_max / 1e6:g} km across",
                              "Check the units of world.size."))
    if min(spec.world.size) < 1.0:
        issues.append(warning("UNIT_SUSPECT", "world.size", f"the world is only {_mm(min(spec.world.size))} across",
                              "Check the units of world.size."))
    for name, pl in model.placements.items():
        if pl.parent is None:
            continue
        smallest = pl.solid.min_dimension()
        if smallest < 1e-3:
            issues.append(warning("UNIT_SUSPECT", f"volumes[{pl.index}].shape",
                                  f"'{name}' is only {smallest * 1e6:.4g} nm thick",
                                  "Check the units of the shape dimensions (nm, um, mm, cm, m)."))
    return issues


def _particle_unknown(name: str) -> Issue:
    table = M.particle_table()
    key = name.strip().lower()
    guess = PARTICLE_ALIASES.get(key)
    if guess is None:
        lower = {n.lower(): n for n in table}
        guess = lower.get(key) or next(iter(difflib.get_close_matches(name, list(table), n=1, cutoff=0.6)), None)
    common = "e-, e+, mu-, mu+, gamma, pi-, pi+, pi0, kaon-, kaon+, kaon0L, proton, neutron, alpha"
    return error("PARTICLE_UNKNOWN", "source.particle", f"'{name}' is not a Geant4 particle name",
                 (f"Use '{guess}'. " if guess else "") + f"Common names: {common}.")


def _valid_physics_lists() -> set[str]:
    lists = M.physics_lists()
    return set(lists["reference_lists"]) | {b + em for b in lists["reference_lists"] for em in lists["em_options"]}


# Reference lists the worker can build through geant4-pybind 0.1.3, checked one by one by
# building and initializing each (Geant4 11.4.1). The others are missing from the bindings,
# need datasets geant4-pybind does not download (QGSP_BIC_AllHP needs G4TENDL), or crash (LBE).
PYBIND_LISTS = frozenset({
    "FTFP_BERT", "FTFP_BERT_TRV", "FTFP_BERT_ATL", "FTFP_BERT_HP", "FTFP_INCLXX", "FTFP_INCLXX_HP", "FTF_BIC",
    "QBBC", "QGSP_BERT", "QGSP_BERT_HP", "QGSP_BIC", "QGSP_BIC_HP", "QGSP_FTFP_BERT", "QGSP_INCLXX",
    "QGSP_INCLXX_HP", "QGS_BIC", "Shielding", "NuBeam"})
# Lists that also take an EM option suffix. The worker rebuilds them from their physics
# constructors with the EM constructor swapped, which is possible only when every constructor
# is in the bindings and takes no arguments.
PYBIND_EM_LISTS = frozenset({
    "FTFP_BERT", "FTFP_BERT_TRV", "FTFP_BERT_ATL", "FTFP_BERT_HP", "FTF_BIC", "QBBC", "QGSP_BERT", "QGSP_BIC",
    "QGSP_BIC_HP", "QGSP_FTFP_BERT", "QGS_BIC", "Shielding", "NuBeam"})


def _pybind_buildable(name: str) -> bool:
    em = next((e for e in M.physics_lists()["em_options"] if name.endswith(e)), None)
    if em is None:
        return name in PYBIND_LISTS
    return name[: -len(em)] in PYBIND_EM_LISTS


def _physics_list_unknown(name: str) -> Issue:
    valid = _valid_physics_lists()
    lower = {v.lower(): v for v in valid}
    guess = lower.get(name.lower()) or next(iter(difflib.get_close_matches(name, sorted(valid), n=1, cutoff=0.6)), None)
    return error("PHYSICS_LIST_UNKNOWN", "physics.list", f"'{name}' is not a Geant4 reference physics list",
                 (f"Use '{guess}'. " if guess else "") + "Good defaults: FTFP_BERT (general HEP), "
                 "FTFP_BERT_EMZ (most precise EM), QGSP_BIC_HP (low-energy hadrons and neutrons), Shielding.")


def _lenient_checks(data: dict) -> list[Issue]:
    """Name checks that still work when the document does not fit the schema.

    They let one validation round report a wrong material or particle name together with
    the schema errors, instead of one round per kind of mistake.
    """
    issues: list[Issue] = []
    table = M.nist_table()
    custom = tuple(data["materials"]) if isinstance(data.get("materials"), dict) else ()

    def material(name, path: str) -> None:
        if isinstance(name, str) and name not in table and name not in custom:
            options, note = M.suggest_material(name, custom)
            hint = note or ((f"Did you mean {' or '.join(repr(o) for o in options)}? " if options else "")
                            + "Search with `g4spec materials <keyword>`, or define it under 'materials'.")
            issues.append(error("MATERIAL_UNKNOWN", path, f"unknown material '{name}'", hint, suggestions=options))

    if isinstance(data.get("world"), dict):
        material(data["world"].get("material"), "world.material")
    if isinstance(data.get("volumes"), list):
        for i, volume in enumerate(data["volumes"]):
            if isinstance(volume, dict):
                material(volume.get("material"), f"volumes[{i}].material")
    source = data.get("source")
    if isinstance(source, dict) and isinstance(source.get("particle"), str) and source["particle"] not in M.particle_table():
        issues.append(_particle_unknown(source["particle"]))
    physics = data.get("physics")
    if isinstance(physics, dict) and isinstance(physics.get("list"), str) and physics["list"] not in _valid_physics_lists():
        issues.append(_physics_list_unknown(physics["list"]))
    return issues


def _check_source(spec: S.Spec, model: GeometryModel | None) -> list[Issue]:
    issues: list[Issue] = []
    src = spec.source
    table = M.particle_table()
    if src.particle not in table:
        issues.append(_particle_unknown(src.particle))
    elif src.particle in ("GenericIon", "GenericMuonicAtom") or src.particle.startswith("adj_"):
        issues.append(error("PARTICLE_UNSUPPORTED", "source.particle",
                            f"'{src.particle}' cannot be used as a source particle in this version",
                            "Heavy ions need Z and A, which the spec does not carry yet. Use proton, alpha, deuteron, ..."))
    elif src.particle.startswith(("nu_", "anti_nu_")):
        issues.append(warning("PARTICLE_INERT", "source.particle",
                              "neutrinos do not interact in Geant4's reference physics lists; nothing will be deposited"))
    elif src.particle in ("geantino", "chargedgeantino"):
        issues.append(info("PARTICLE_INERT", "source.particle",
                           "geantinos only trace geometry and deposit no energy; `g4spec scan` does this for any spec"))
    if src.energy > 1.0e8:
        issues.append(warning("ENERGY_SUSPECT", "source.energy", f"{src.energy / 1e6:g} TeV is above the range the "
                              "reference physics lists are validated for (about 100 TeV)", "Check the unit."))
    elif src.energy < 1.0e-3:
        issues.append(warning("ENERGY_SUSPECT", "source.energy", f"{src.energy * 1e6:g} eV is below the range of the "
                              "standard electromagnetic models (about 1 keV)", "Check the unit."))
    if model is not None:
        pos = np.asarray(src.position)
        half = np.asarray(spec.world.size) / 2.0
        if np.any(np.abs(pos) >= half):
            axes = [f"{'xyz'[a]} = {_mm(pos[a])} (world spans +-{_mm(half[a])})" for a in range(3) if abs(pos[a]) >= half[a]]
            issues.append(error("SOURCE_OUTSIDE_WORLD", "source.position",
                                f"the source is outside the world: {'; '.join(axes)}",
                                "Move the source inside the world or enlarge world.size."))
        else:
            sigma = np.asarray(src.position_sigma)
            reach = [a for a in range(3) if sigma[a] > 0 and abs(pos[a]) + 4 * sigma[a] > half[a]]
            if reach:
                issues.append(warning(
                    "SOURCE_SPREAD_OUTSIDE_WORLD", "source.position_sigma",
                    f"the beam spot reaches the edge of the world along {', '.join('xyz'[a] for a in reach)} "
                    "(position + 4 sigma is outside); vertices that fall outside are drawn again",
                    "Reduce source.position_sigma, move the source, or enlarge world.size."))
    return issues


def _check_physics(spec: S.Spec, model: GeometryModel | None) -> list[Issue]:
    issues: list[Issue] = []
    valid = _valid_physics_lists()
    name = spec.physics.list
    if name not in valid:
        issues.append(_physics_list_unknown(name))
    elif not _pybind_buildable(name):
        issues.append(error(
            "PHYSICS_LIST_UNSUPPORTED", "physics.list",
            f"'{name}' is a Geant4 reference list, but g4spec cannot build it through geant4-pybind",
            "Use FTFP_BERT (general HEP), FTFP_BERT_EMZ (most precise EM), QGSP_BIC_HP (low-energy hadrons and "
            "neutrons), QBBC or Shielding. EM options (_EMZ, _LIV, ...) work on FTFP_BERT, QGSP_BIC_HP, QBBC, "
            "Shielding and most FTFP/QGSP lists without _INCLXX."))
    elif "LEND" in name:
        issues.append(warning("PHYSICS_DATA_EXTRA", "physics.list",
                              f"'{name}' needs the G4LEND data set, which geant4-pybind does not download"))
    if model is not None:
        cut = spec.physics.production_cut
        thin = [(pl.solid.min_dimension(), n) for n, pl in model.placements.items() if pl.sensitive]
        if thin:
            smallest, which = min(thin)
            if cut > smallest / 3.0:
                issues.append(warning(
                    "PRODUCTION_CUT_COARSE", "physics.production_cut",
                    f"the production cut ({_mm(cut)}) is not small compared with sensitive volume '{which}' "
                    f"({_mm(smallest)} thick); energy deposits in thin layers then depend on the cut",
                    f"Set physics.production_cut to about {_mm(float(f'{smallest / 5.0:.2g}'))} or less."))
    return issues


def _check_scoring(spec: S.Spec, model: GeometryModel) -> list[Issue]:
    issues: list[Issue] = []
    sensitive = [n for n, pl in model.placements.items() if pl.sensitive]
    if not sensitive:
        issues.append(warning("NO_SENSITIVE_VOLUME", "volumes", "no volume is marked sensitive, so a run would record nothing",
                              "Add sensitive: true to the volumes whose energy deposit you want."))
    for name in sensitive:
        sc = model.scoring(name)
        if sc["multi_level"]:
            pl = model.placements[name]
            issues.append(warning(
                "SCORING_MULTI_LEVEL", f"volumes[{pl.index}]",
                f"'{name}' is replicated at more than one level of the volume tree; per-copy results are indexed by "
                f"the copies of '{sc['level']}' and summed over the outer copies",
                "For a full cell index, flatten the layout: give the sensitive volume one grid repeat with parent 'world'."))
    return issues


def _beam_axis(spec: S.Spec, model: GeometryModel, mats: dict[str, M.MaterialInfo]) -> tuple[dict | None, list[Issue]]:
    issues: list[Issue] = []
    src = spec.source
    if src.isotropic:
        return None, issues
    segments = model.trace(src.position, src.direction)
    if not segments:
        return None, issues
    rows: dict[str, dict] = {}
    total_x0 = total_lambda = 0.0
    for seg in segments:
        mat = mats.get(seg["material"])
        x0 = seg["length"] / (mat.x0_cm * 10.0) if mat else 0.0
        lam = seg["length"] / (mat.lambda_int_cm * 10.0) if mat else 0.0
        seg["x0"], seg["lambda_int"] = x0, lam
        row = rows.setdefault(seg["volume"], {"volume": seg["volume"], "material": seg["material"], "length_mm": 0.0,
                                              "x0": 0.0, "lambda_int": 0.0, "crossings": 0})
        row["length_mm"] += seg["length"]
        row["x0"] += x0
        row["lambda_int"] += lam
        row["crossings"] += 1
        total_x0 += x0
        total_lambda += lam
    first = segments[0]
    if first["volume"] != WORLD:
        issues.append(info("SOURCE_INSIDE_VOLUME", "source.position",
                           f"the source starts inside volume '{first['volume']}'"))
    sensitive = {n for n, pl in model.placements.items() if pl.sensitive}
    hit = [s for s in segments if s["volume"] in sensitive]
    if sensitive and not hit:
        d = np.asarray(src.direction, dtype=float)
        d = d / np.linalg.norm(d)
        end = np.asarray(src.position) + d * segments[-1]["t1"]
        issues.append(warning(
            "BEAM_MISSES_SENSITIVE", "source",
            "the beam axis does not cross any sensitive volume: it travels from "
            f"[{', '.join(_mm(x) for x in src.position)}] to [{', '.join(_mm(x) for x in end)}] "
            f"through {', '.join(dict.fromkeys(s['volume'] for s in segments))}",
            "Check source.position and source.direction against the volume bounds listed in the summary."))

    def clean(seg: dict) -> dict:
        return {"volume": seg["volume"], "copy": seg["score_copy"], "material": seg["material"],
                "from_mm": round(seg["t0"], 6), "to_mm": round(seg["t1"], 6), "length_mm": round(seg["length"], 6),
                "x0": float(f"{seg['x0']:.6g}"), "lambda_int": float(f"{seg['lambda_int']:.6g}")}

    beam = {
        "path_mm": round(segments[-1]["t1"] - segments[0]["t0"], 6),
        "total_x0": float(f"{total_x0:.6g}"),
        "total_lambda_int": float(f"{total_lambda:.6g}"),
        "by_volume": [{**r, "length_mm": round(r["length_mm"], 6), "x0": float(f"{r['x0']:.6g}"),
                       "lambda_int": float(f"{r['lambda_int']:.6g}")} for r in rows.values()],
        "first_sensitive_at_mm": round(hit[0]["t0"], 6) if hit else None,
        "n_segments": len(segments),
        "segments": [clean(s) for s in segments[:MAX_REPORTED_SEGMENTS]],
    }
    if len(segments) > MAX_REPORTED_SEGMENTS:
        beam["segments_truncated"] = True
    return beam, issues


def _summary(spec: S.Spec, model: GeometryModel, mats: dict[str, M.MaterialInfo]) -> dict[str, Any]:
    volumes = []
    total_mass = 0.0
    for name, pl in model.placements.items():
        if pl.parent is None:
            continue
        own = pl.solid.volume()
        for child in pl.children:
            c = model.placements[child]
            own -= c.solid.volume() * c.n_copies
        mat = mats.get(pl.material)
        instances = model.n_instances(name)
        mass = max(own, 0.0) * 1e-3 * (mat.density_g_cm3 if mat else 0.0) * 1e-3 * instances  # mm3 -> cm3 -> g -> kg
        total_mass += mass
        lo, hi = model.world_bounds(name)
        sc = model.scoring(name)
        entry = {
            "name": name, "shape": pl.solid.kind, "material": pl.material, "parent": pl.parent,
            "copies": pl.n_copies, "instances": instances, "sensitive": pl.sensitive,
            "bounds_mm": {"min": [round(float(x), 6) for x in lo], "max": [round(float(x), 6) for x in hi]},
            "volume_cm3": float(f"{pl.solid.volume() * 1e-3:.6g}"),
            "mass_kg": float(f"{mass:.6g}"),
        }
        if pl.sensitive:
            entry["scoring"] = {"index_volume": sc["level"], "n_index": sc["n_index"], "depth": sc["depth"],
                                "grid": list(sc["grid"])}
        volumes.append(entry)
    return {
        "name": spec.name,
        "spec_hash": spec.spec_hash(),
        "geometry_hash": spec.geometry_hash(),
        "world": {"size_mm": list(spec.world.size), "material": spec.world.material},
        "volumes": volumes,
        "materials": [m.to_dict() for m in mats.values()],
        "total_mass_kg": float(f"{total_mass:.6g}"),
        "n_placements": int(sum(v["instances"] for v in volumes)),
        "source": {"particle": spec.source.particle, "energy_MeV": spec.source.energy},
        "physics_list": spec.physics.list,
        "events": spec.run.events,
        "seed": spec.run.seed,
    }


def validate(source: Any) -> Report:
    """Check a spec (dict, JSON/YAML text, path, or :class:`Spec`) without running Geant4."""
    if isinstance(source, S.Spec):
        spec, issues = source, []
    else:
        data, issues = S.read_source(source)
        if data is None:
            return Report(issues=list(issues))
        spec, issues = S.load_spec(data)
        if spec is None:
            return Report(issues=list(issues) + _lenient_checks(data))
    report = Report(issues=list(issues), spec=spec)

    structure = _check_structure(spec)
    report.issues += structure
    mats, material_issues = M.resolve_materials(spec)
    report.issues += material_issues

    model: GeometryModel | None = None
    geometry_ok = False
    if not has_errors(structure):
        model = GeometryModel(spec)
        geometry = _check_containment(model) + _check_overlaps(model)
        report.issues += geometry + _check_dimensions(spec, model)
        geometry_ok = not has_errors(geometry)
        report.issues += _check_scoring(spec, model)
    source_issues = _check_source(spec, model)
    report.issues += source_issues
    report.issues += _check_physics(spec, model)

    if model is not None:
        report.summary = _summary(spec, model, mats)
        if geometry_ok and not any(i.code == "SOURCE_OUTSIDE_WORLD" for i in source_issues):
            beam, beam_issues = _beam_axis(spec, model, mats)
            report.issues += beam_issues
            if beam is not None:
                report.summary["beam_axis"] = beam
        if spec.run.events * max(spec.source.energy, 1.0) / 1000.0 > 2.0e5:
            report.issues.append(info(
                "RUN_COST", "run.events",
                f"{spec.run.events:,} events at {spec.source.energy / 1000.0:g} GeV may take a long time; shower CPU time "
                "grows roughly in proportion to the particle energy",
                "Run a short pilot first (events: 100) or give the run a time budget (max_seconds)."))
    order = {"error": 0, "warning": 1, "info": 2}
    report.issues.sort(key=lambda i: order[i.severity])
    return report
