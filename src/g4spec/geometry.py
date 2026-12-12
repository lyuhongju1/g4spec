"""Pure-Python geometry: solids, placements, point location and ray tracing.

This mirrors what Geant4 will build from the compiled GDML, closely enough to catch
overlaps and protrusions before a run and to trace a ray through the detector without
starting Geant4.  ``tests/test_geant4.py`` checks it against Geant4 itself.

All lengths are in mm, all angles in radians.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

import numpy as np

from . import spec as S

TOL = 1e-6  # mm; contact closer than this is treated as touching, not overlapping
INF = math.inf
Interval = tuple[float, float]


# --------------------------------------------------------------------------- rotations
def rotation_matrix(rx: float, ry: float, rz: float) -> np.ndarray:
    """Active rotation about the fixed x axis, then y, then z: R = Rz @ Ry @ Rx."""
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    mx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=float)
    my = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=float)
    mz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=float)
    return mz @ my @ mx


def gdml_rotation(matrix: np.ndarray) -> tuple[float, float, float]:
    """GDML ``<rotation x y z>`` angles (radians) that make Geant4 place a daughter with ``matrix``.

    Geant4's GDML reader builds Rz(z)·Ry(y)·Rx(x) and places the daughter with its
    inverse, so the active rotation is Rx(-x)·Ry(-y)·Rz(-z).  We decompose ``matrix``
    in that form.
    """
    r = np.asarray(matrix, dtype=float)
    s = min(1.0, max(-1.0, r[0, 2]))
    beta = math.asin(s)
    if abs(s) < 1.0 - 1e-12:
        alpha = math.atan2(-r[1, 2], r[2, 2])
        gamma = math.atan2(-r[0, 1], r[0, 0])
    else:  # gimbal lock: only alpha -/+ gamma is defined
        gamma = 0.0
        alpha = math.atan2(r[1, 0] * math.copysign(1.0, s), r[1, 1])
    out = tuple(0.0 if abs(a) < 1e-15 else -a for a in (alpha, beta, gamma))
    return out  # type: ignore[return-value]


# --------------------------------------------------------------------------- interval sets
def _intersect(a: list[Interval], b: list[Interval]) -> list[Interval]:
    out, i, j = [], 0, 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if lo < hi:
            out.append((lo, hi))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def _union(a: list[Interval], b: list[Interval]) -> list[Interval]:
    out: list[Interval] = []
    for lo, hi in sorted(a + b):
        if out and lo <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


def _complement(a: list[Interval]) -> list[Interval]:
    out, cursor = [], -INF
    for lo, hi in a:
        if lo > cursor:
            out.append((cursor, lo))
        cursor = max(cursor, hi)
    if cursor < INF:
        out.append((cursor, INF))
    return out


def _linear_leq(a: float, b: float) -> list[Interval]:
    """Set of t with a*t + b <= 0."""
    if abs(a) < 1e-300:
        return [(-INF, INF)] if b <= 0 else []
    root = -b / a
    return [(-INF, root)] if a > 0 else [(root, INF)]


def _quadratic_leq(a: float, b: float, c: float) -> list[Interval]:
    """Set of t with a*t^2 + b*t + c <= 0."""
    scale = max(abs(a), abs(b), abs(c), 1e-300)
    if abs(a) < 1e-14 * scale:
        return _linear_leq(b, c)
    disc = b * b - 4.0 * a * c
    if disc <= 0:
        return [] if a > 0 else [(-INF, INF)]
    q = -0.5 * (b + math.copysign(math.sqrt(disc), b))
    r1 = q / a
    r2 = c / q if q != 0 else r1
    lo, hi = min(r1, r2), max(r1, r2)
    return [(lo, hi)] if a > 0 else [(-INF, lo), (hi, INF)]


def _slab(o: float, d: float, h: float) -> list[Interval]:
    """Set of t with |o + t*d| <= h."""
    return _intersect(_linear_leq(d, o - h), _linear_leq(-d, -o - h))


# --------------------------------------------------------------------------- solids
class Solid:
    """A solid in its own frame, centred on the origin."""

    kind = "solid"
    convex = False

    def sdf(self, p: np.ndarray) -> np.ndarray:  # pragma: no cover - interface
        """Signed distance-like value: negative inside, positive outside, ~distance near the surface."""
        raise NotImplementedError

    def inside(self, p: np.ndarray, margin: float = 0.0) -> np.ndarray:
        return self.sdf(p) < -margin

    def half_extent(self) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError

    def volume(self) -> float:  # pragma: no cover - interface
        raise NotImplementedError

    def min_dimension(self) -> float:  # pragma: no cover - interface
        raise NotImplementedError

    def surface_points(self, n: int, rng: np.random.Generator) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError

    def hull_points(self) -> np.ndarray:
        """Points whose convex hull contains the solid (exactly for boxes and trapezoids)."""
        raise NotImplementedError

    def ray_intervals(self, o: Sequence[float], d: Sequence[float]) -> list[Interval]:  # pragma: no cover
        """Parameter intervals of the line o + t*d that lie inside the solid."""
        raise NotImplementedError


def _on_faces(h: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    pts = rng.uniform(-1.0, 1.0, size=(n, 3)) * h
    axis = rng.integers(0, 3, size=n)
    sign = rng.choice([-1.0, 1.0], size=n)
    pts[np.arange(n), axis] = sign * h[axis]
    return pts


class BoxSolid(Solid):
    kind = "box"
    convex = True

    def __init__(self, size: Sequence[float]):
        self.h = np.asarray(size, dtype=float) / 2.0

    def sdf(self, p):
        q = np.abs(p) - self.h
        outside = np.linalg.norm(np.maximum(q, 0.0), axis=-1)
        return outside + np.minimum(np.max(q, axis=-1), 0.0)

    def half_extent(self):
        return self.h.copy()

    def volume(self):
        return float(8.0 * np.prod(self.h))

    def min_dimension(self):
        return float(2.0 * self.h.min())

    def hull_points(self):
        signs = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], dtype=float)
        return signs * self.h

    def surface_points(self, n, rng):
        corners = self.hull_points()
        grid = np.array([[a, b, c] for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)
                         if (abs(a) + abs(b) + abs(c)) >= 1 and max(abs(a), abs(b), abs(c)) == 1], dtype=float) * self.h
        return np.vstack([corners, grid, _on_faces(self.h, max(n - 34, 0), rng)])

    def ray_intervals(self, o, d):
        out = [(-INF, INF)]
        for i in range(3):
            out = _intersect(out, _slab(o[i], d[i], self.h[i]))
        return out


class TubeSolid(Solid):
    kind = "tube"

    def __init__(self, rmax: float, rmin: float, length: float, phi_start: float = 0.0, phi_delta: float = 2 * math.pi):
        self.rmax, self.rmin, self.hz = float(rmax), float(rmin), float(length) / 2.0
        self.phi0, self.dphi = float(phi_start), float(phi_delta)
        self.full = self.dphi >= 2 * math.pi - 1e-12
        self.convex = self.rmin == 0 and (self.full or self.dphi <= math.pi)
        phi1 = self.phi0 + self.dphi
        self._n_start = np.array([-math.sin(self.phi0), math.cos(self.phi0)])
        self._n_end = np.array([math.sin(phi1), -math.cos(phi1)])

    def _phi_sdf(self, p):
        d_start = -(p[..., 0] * self._n_start[0] + p[..., 1] * self._n_start[1])
        d_end = -(p[..., 0] * self._n_end[0] + p[..., 1] * self._n_end[1])
        return np.maximum(d_start, d_end) if self.dphi <= math.pi else np.minimum(d_start, d_end)

    def sdf(self, p):
        r = np.hypot(p[..., 0], p[..., 1])
        d = np.maximum(r - self.rmax, np.abs(p[..., 2]) - self.hz)
        if self.rmin > 0:
            d = np.maximum(d, self.rmin - r)
        if not self.full:
            d = np.maximum(d, self._phi_sdf(p))
        return d

    def half_extent(self):
        return np.array([self.rmax, self.rmax, self.hz])

    def volume(self):
        return float((self.rmax ** 2 - self.rmin ** 2) * self.hz * self.dphi)

    def min_dimension(self):
        return float(min(2 * self.hz, self.rmax - self.rmin))

    def _angles(self, k: int) -> np.ndarray:
        if self.full:
            return np.arange(k) * (2 * math.pi / k)
        return self.phi0 + np.linspace(0.0, self.dphi, k)

    def hull_points(self):
        phi = self._angles(720)
        ring = np.stack([self.rmax * np.cos(phi), self.rmax * np.sin(phi)], axis=1)
        pts = [np.column_stack([ring, np.full(len(phi), z)]) for z in (-self.hz, self.hz)]
        if not self.full:
            inner = max(self.rmin, 0.0)
            ends = np.array([[inner * math.cos(a), inner * math.sin(a)] for a in (self.phi0, self.phi0 + self.dphi)])
            pts += [np.column_stack([ends, np.full(2, z)]) for z in (-self.hz, self.hz)]
        return np.vstack(pts)

    def surface_points(self, n, rng):
        pts = [self.hull_points()[::4]]
        m = max(n // 4, 8)
        phi = (rng.uniform(0, 2 * math.pi, m) if self.full else self.phi0 + rng.uniform(0, self.dphi, m))
        z = rng.uniform(-self.hz, self.hz, m)
        pts.append(np.column_stack([self.rmax * np.cos(phi), self.rmax * np.sin(phi), z]))
        if self.rmin > 0:
            pts.append(np.column_stack([self.rmin * np.cos(phi), self.rmin * np.sin(phi), z]))
        r = np.sqrt(rng.uniform(self.rmin ** 2, self.rmax ** 2, m))
        cap = rng.choice([-self.hz, self.hz], m)
        pts.append(np.column_stack([r * np.cos(phi), r * np.sin(phi), cap]))
        if not self.full:
            for a in (self.phi0, self.phi0 + self.dphi):
                rr = rng.uniform(self.rmin, self.rmax, m // 2 + 1)
                zz = rng.uniform(-self.hz, self.hz, m // 2 + 1)
                pts.append(np.column_stack([rr * math.cos(a), rr * math.sin(a), zz]))
        return np.vstack(pts)

    def ray_intervals(self, o, d):
        a = d[0] * d[0] + d[1] * d[1]
        b = 2.0 * (o[0] * d[0] + o[1] * d[1])
        rr = o[0] * o[0] + o[1] * o[1]
        out = _intersect(_slab(o[2], d[2], self.hz), _quadratic_leq(a, b, rr - self.rmax ** 2))
        if self.rmin > 0 and out:
            out = _intersect(out, _complement(_quadratic_leq(a, b, rr - self.rmin ** 2)))
        if not self.full and out:
            start = _linear_leq(-(d[0] * self._n_start[0] + d[1] * self._n_start[1]),
                                -(o[0] * self._n_start[0] + o[1] * self._n_start[1]))
            end = _linear_leq(-(d[0] * self._n_end[0] + d[1] * self._n_end[1]),
                              -(o[0] * self._n_end[0] + o[1] * self._n_end[1]))
            wedge = _intersect(start, end) if self.dphi <= math.pi else _union(start, end)
            out = _intersect(out, wedge)
        return out


class SphereSolid(Solid):
    kind = "sphere"

    def __init__(self, rmax: float, rmin: float = 0.0):
        self.rmax, self.rmin = float(rmax), float(rmin)
        self.convex = self.rmin == 0

    def sdf(self, p):
        r = np.linalg.norm(p, axis=-1)
        d = r - self.rmax
        return np.maximum(d, self.rmin - r) if self.rmin > 0 else d

    def half_extent(self):
        return np.full(3, self.rmax)

    def volume(self):
        return float(4.0 / 3.0 * math.pi * (self.rmax ** 3 - self.rmin ** 3))

    def min_dimension(self):
        return float(self.rmax - self.rmin) if self.rmin > 0 else float(2 * self.rmax)

    @staticmethod
    def _directions(n: int, rng: np.random.Generator) -> np.ndarray:
        v = rng.normal(size=(n, 3))
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def hull_points(self):
        axes = np.vstack([np.eye(3), -np.eye(3)])
        k = np.arange(2000)
        z = 1 - 2 * (k + 0.5) / 2000  # Fibonacci sphere: even coverage
        phi = k * math.pi * (3 - math.sqrt(5))
        rho = np.sqrt(1 - z * z)
        fib = np.column_stack([rho * np.cos(phi), rho * np.sin(phi), z])
        return np.vstack([axes, fib]) * self.rmax

    def surface_points(self, n, rng):
        pts = [self.hull_points()[:: max(1, 2006 // max(n, 1))]]
        if self.rmin > 0:
            pts.append(self._directions(max(n // 2, 8), rng) * self.rmin)
        return np.vstack(pts)

    def ray_intervals(self, o, d):
        a = d[0] * d[0] + d[1] * d[1] + d[2] * d[2]
        b = 2.0 * (o[0] * d[0] + o[1] * d[1] + o[2] * d[2])
        rr = o[0] * o[0] + o[1] * o[1] + o[2] * o[2]
        out = _quadratic_leq(a, b, rr - self.rmax ** 2)
        if self.rmin > 0 and out:
            out = _intersect(out, _complement(_quadratic_leq(a, b, rr - self.rmin ** 2)))
        return out


class ConeSolid(Solid):
    kind = "cone"

    def __init__(self, rmax1: float, rmax2: float, rmin1: float, rmin2: float, length: float):
        self.rmax1, self.rmax2, self.rmin1, self.rmin2 = float(rmax1), float(rmax2), float(rmin1), float(rmin2)
        self.hz = float(length) / 2.0
        self.hollow = self.rmin1 > 0 or self.rmin2 > 0
        self.convex = not self.hollow
        self._ao, self._bo = (self.rmax1 + self.rmax2) / 2.0, (self.rmax2 - self.rmax1) / (2.0 * self.hz)
        self._ai, self._bi = (self.rmin1 + self.rmin2) / 2.0, (self.rmin2 - self.rmin1) / (2.0 * self.hz)

    def sdf(self, p):
        r = np.hypot(p[..., 0], p[..., 1])
        z = p[..., 2]
        d = np.maximum((r - (self._ao + self._bo * z)) / math.sqrt(1 + self._bo ** 2), np.abs(z) - self.hz)
        if self.hollow:
            d = np.maximum(d, ((self._ai + self._bi * z) - r) / math.sqrt(1 + self._bi ** 2))
        return d

    def half_extent(self):
        r = max(self.rmax1, self.rmax2)
        return np.array([r, r, self.hz])

    def volume(self):
        length = 2 * self.hz
        outer = math.pi / 3.0 * length * (self.rmax1 ** 2 + self.rmax1 * self.rmax2 + self.rmax2 ** 2)
        inner = math.pi / 3.0 * length * (self.rmin1 ** 2 + self.rmin1 * self.rmin2 + self.rmin2 ** 2)
        return float(outer - inner)

    def min_dimension(self):
        wall = max(self.rmax1 - self.rmin1, self.rmax2 - self.rmin2)
        return float(min(2 * self.hz, wall if self.hollow else 2 * max(self.rmax1, self.rmax2)))

    def hull_points(self):
        phi = np.arange(720) * (2 * math.pi / 720)
        pts = []
        for r, z in ((self.rmax1, -self.hz), (self.rmax2, self.hz)):
            pts.append(np.column_stack([r * np.cos(phi), r * np.sin(phi), np.full(len(phi), z)]))
        return np.vstack(pts)

    def surface_points(self, n, rng):
        pts = [self.hull_points()[::4]]
        m = max(n // 4, 8)
        phi = rng.uniform(0, 2 * math.pi, m)
        z = rng.uniform(-self.hz, self.hz, m)
        ro = self._ao + self._bo * z
        pts.append(np.column_stack([ro * np.cos(phi), ro * np.sin(phi), z]))
        if self.hollow:
            ri = self._ai + self._bi * z
            pts.append(np.column_stack([ri * np.cos(phi), ri * np.sin(phi), z]))
        for (r_in, r_out, cap) in ((self.rmin1, self.rmax1, -self.hz), (self.rmin2, self.rmax2, self.hz)):
            r = np.sqrt(rng.uniform(r_in ** 2, max(r_out ** 2, r_in ** 2), m // 2 + 1))
            a = rng.uniform(0, 2 * math.pi, m // 2 + 1)
            pts.append(np.column_stack([r * np.cos(a), r * np.sin(a), np.full(len(r), cap)]))
        return np.vstack(pts)

    @staticmethod
    def _cone_quadratic(o, d, a, b):
        radial = a + b * o[2]
        return (d[0] * d[0] + d[1] * d[1] - (b * d[2]) ** 2,
                2.0 * (o[0] * d[0] + o[1] * d[1] - b * d[2] * radial),
                o[0] * o[0] + o[1] * o[1] - radial * radial)

    def ray_intervals(self, o, d):
        out = _intersect(_slab(o[2], d[2], self.hz), _quadratic_leq(*self._cone_quadratic(o, d, self._ao, self._bo)))
        if self.hollow and out:
            out = _intersect(out, _complement(_quadratic_leq(*self._cone_quadratic(o, d, self._ai, self._bi))))
        return out


class TrdSolid(Solid):
    kind = "trd"
    convex = True

    def __init__(self, x1: float, x2: float, y1: float, y2: float, length: float):
        self.x1, self.x2, self.y1, self.y2 = float(x1) / 2, float(x2) / 2, float(y1) / 2, float(y2) / 2  # half widths
        self.hz = float(length) / 2.0
        self._ax, self._bx = (self.x1 + self.x2) / 2.0, (self.x2 - self.x1) / (2.0 * self.hz)
        self._ay, self._by = (self.y1 + self.y2) / 2.0, (self.y2 - self.y1) / (2.0 * self.hz)

    def sdf(self, p):
        z = p[..., 2]
        dx = (np.abs(p[..., 0]) - (self._ax + self._bx * z)) / math.sqrt(1 + self._bx ** 2)
        dy = (np.abs(p[..., 1]) - (self._ay + self._by * z)) / math.sqrt(1 + self._by ** 2)
        return np.maximum(np.maximum(dx, dy), np.abs(z) - self.hz)

    def half_extent(self):
        return np.array([max(self.x1, self.x2), max(self.y1, self.y2), self.hz])

    def volume(self):
        x1, x2, y1, y2 = 2 * self.x1, 2 * self.x2, 2 * self.y1, 2 * self.y2
        return float(2 * self.hz / 6.0 * (2 * x1 * y1 + x1 * y2 + x2 * y1 + 2 * x2 * y2))

    def min_dimension(self):
        return float(min(2 * self.hz, 2 * max(self.x1, self.x2), 2 * max(self.y1, self.y2)))

    def hull_points(self):
        pts = []
        for hx, hy, z in ((self.x1, self.y1, -self.hz), (self.x2, self.y2, self.hz)):
            pts += [[sx * hx, sy * hy, z] for sx in (-1, 1) for sy in (-1, 1)]
        return np.array(pts, dtype=float)

    def surface_points(self, n, rng):
        m = max(n // 3, 8)
        z = rng.uniform(-self.hz, self.hz, m)
        hx, hy = self._ax + self._bx * z, self._ay + self._by * z
        u = rng.uniform(-1, 1, m)
        side_x = np.column_stack([rng.choice([-1.0, 1.0], m) * hx, u * hy, z])
        side_y = np.column_stack([u * hx, rng.choice([-1.0, 1.0], m) * hy, z])
        caps = []
        for hx0, hy0, z0 in ((self.x1, self.y1, -self.hz), (self.x2, self.y2, self.hz)):
            k = m // 2 + 1
            caps.append(np.column_stack([rng.uniform(-1, 1, k) * hx0, rng.uniform(-1, 1, k) * hy0, np.full(k, z0)]))
        return np.vstack([self.hull_points(), side_x, side_y] + caps)

    def ray_intervals(self, o, d):
        out = _slab(o[2], d[2], self.hz)
        for axis, a, b in ((0, self._ax, self._bx), (1, self._ay, self._by)):
            base = a + b * o[2]
            out = _intersect(out, _linear_leq(d[axis] - b * d[2], o[axis] - base))
            out = _intersect(out, _linear_leq(-d[axis] - b * d[2], -o[axis] - base))
        return out


def _nelder_mead(f: Callable[[np.ndarray], float], x0: np.ndarray, step: float, max_evals: int = 600,
                 xtol: float = 1e-9) -> tuple[np.ndarray, float, int]:
    """Minimise ``f`` over R^3 from ``x0`` (Nelder-Mead, standard coefficients). Returns (x, f(x), evaluations)."""
    simplex = np.vstack([x0, x0 + step * np.eye(3)])
    values = np.array([f(x) for x in simplex])
    evals = 4
    while evals < max_evals:
        order = np.argsort(values)
        simplex, values = simplex[order], values[order]
        if np.max(np.abs(simplex[1:] - simplex[0])) < xtol:
            break
        centroid = simplex[:3].mean(axis=0)
        reflected = centroid + (centroid - simplex[3]); fr = f(reflected); evals += 1
        if fr < values[0]:
            expanded = centroid + 2.0 * (centroid - simplex[3]); fe = f(expanded); evals += 1
            simplex[3], values[3] = (expanded, fe) if fe < fr else (reflected, fr)
        elif fr < values[2]:
            simplex[3], values[3] = reflected, fr
        else:
            inside = fr >= values[3]
            contracted = centroid + 0.5 * ((simplex[3] if inside else reflected) - centroid)
            fc = f(contracted); evals += 1
            if fc < min(fr, values[3]):
                simplex[3], values[3] = contracted, fc
            else:  # shrink towards the best vertex
                simplex[1:] = simplex[0] + 0.5 * (simplex[1:] - simplex[0])
                values[1:] = [f(x) for x in simplex[1:]]
                evals += 3
    k = int(np.argmin(values))
    return simplex[k], float(values[k]), evals


def deepest_common_point(sdf_a: Callable[[np.ndarray], np.ndarray], sdf_b: Callable[[np.ndarray], np.ndarray],
                         starts: np.ndarray, scale: float, restarts: int = 3) -> tuple[float, np.ndarray]:
    """Minimise max(sdf_a(p), sdf_b(p)) over points p, from each of ``starts``.

    The two solids share interior points exactly when the minimum is negative, and for two
    convex solids the function is convex, so a local search finds the global minimum. Sampling
    surface points alone misses shallow contacts away from the sampled points. ``sdf_a`` and
    ``sdf_b`` take points in a common frame. Returns (minimum, point).
    """
    def f(p):
        p = np.asarray(p, dtype=float)[None, :]
        return float(max(sdf_a(p)[0], sdf_b(p)[0]))

    best, best_x = math.inf, None
    for x0 in starts:
        x, v, step = np.asarray(x0, dtype=float), math.inf, scale
        for _ in range(restarts):  # restart with a fresh, smaller simplex: Nelder-Mead can stall on kinks
            x, v_new, _ = _nelder_mead(f, x, step)
            if v_new >= v - 1e-12:
                v = min(v, v_new)
                break
            v, step = v_new, max(step * 0.1, 1e-6)
        if v < best:
            best, best_x = v, x
    return best, best_x


def make_solid(shape) -> Solid:
    if isinstance(shape, S.Box):
        return BoxSolid(shape.size)
    if isinstance(shape, S.Tube):
        return TubeSolid(shape.rmax, shape.rmin, shape.length, shape.phi_start, shape.phi_delta)
    if isinstance(shape, S.Sphere):
        return SphereSolid(shape.rmax, shape.rmin)
    if isinstance(shape, S.Cone):
        return ConeSolid(shape.rmax1, shape.rmax2, shape.rmin1, shape.rmin2, shape.length)
    if isinstance(shape, S.Trd):
        return TrdSolid(shape.x1, shape.x2, shape.y1, shape.y2, shape.length)
    raise TypeError(f"unsupported shape {type(shape).__name__}")


# --------------------------------------------------------------------------- placements
WORLD = "world"


@dataclass
class Placement:
    """All copies of one volume, expressed in its parent's frame."""

    name: str
    index: int                     # position in spec.volumes; -1 for the world
    parent: str | None
    solid: Solid
    material: str
    sensitive: bool
    rotation: np.ndarray           # 3x3, shared by all copies
    translations: np.ndarray       # (n_copies, 3); row i is copy number i
    grid: tuple[int, int, int] = (1, 1, 1)
    pitch: tuple[float, float, float] = (0.0, 0.0, 0.0)
    children: list[str] = field(default_factory=list)
    level: int = 0                 # depth in the volume tree; world = 0

    @property
    def n_copies(self) -> int:
        return len(self.translations)

    def bounding_half_extent(self) -> np.ndarray:
        """Half size of the axis-aligned box (parent frame) around one copy."""
        return np.abs(self.rotation) @ self.solid.half_extent()


def copy_translations(volume) -> np.ndarray:
    base = np.asarray(volume.position, dtype=float)
    if volume.repeat is None:
        return base[None, :]
    nx, ny, nz = volume.repeat.count
    pitch = np.asarray(volume.repeat.pitch, dtype=float)
    ix, iy, iz = np.meshgrid(np.arange(nx), np.arange(ny), np.arange(nz), indexing="ij")
    # copy number = ix + nx * (iy + ny * iz): x runs fastest
    idx = np.stack([ix.transpose(2, 1, 0).ravel(), iy.transpose(2, 1, 0).ravel(), iz.transpose(2, 1, 0).ravel()], axis=1).astype(float)
    if volume.repeat.anchor == "center":
        idx -= (np.array([nx, ny, nz], dtype=float) - 1.0) / 2.0
    return base + idx * pitch


@dataclass
class Instances:
    """Every physical occurrence of a volume in world coordinates."""

    rotations: np.ndarray      # (m, 3, 3)
    translations: np.ndarray   # (m, 3)
    copy: np.ndarray           # (m,) the volume's own copy number
    score_copy: np.ndarray     # (m,) copy number at the scoring depth (see GeometryModel.scoring)


class GeometryModel:
    """The volume tree of a spec, with the queries validation and ray tracing need.

    Build it only from a spec whose names and parents are consistent
    (``validate`` checks that first).
    """

    def __init__(self, spec: S.Spec):
        self.spec = spec
        world = Placement(WORLD, -1, None, BoxSolid(spec.world.size), spec.world.material, False,
                          np.eye(3), np.zeros((1, 3)))
        self.placements: dict[str, Placement] = {WORLD: world}
        for i, v in enumerate(spec.volumes):
            repeat = v.repeat
            self.placements[v.name] = Placement(
                v.name, i, v.parent, make_solid(v.shape), v.material, v.sensitive,
                rotation_matrix(*v.rotation), copy_translations(v),
                tuple(repeat.count) if repeat else (1, 1, 1),
                tuple(repeat.pitch) if repeat else (0.0, 0.0, 0.0))
        for name, pl in self.placements.items():
            if pl.parent is not None:
                self.placements[pl.parent].children.append(name)
        self._assign_levels(WORLD, 0)
        self._instances: dict[str, Instances] = {}

    def _assign_levels(self, name: str, level: int) -> None:
        self.placements[name].level = level
        for child in self.placements[name].children:
            self._assign_levels(child, level + 1)

    # -- tree helpers
    def ancestors(self, name: str) -> list[str]:
        """Chain from the volume itself up to the world."""
        chain = [name]
        while self.placements[chain[-1]].parent is not None:
            chain.append(self.placements[chain[-1]].parent)
        return chain

    def depth_first(self) -> list[str]:
        """Volume names with every daughter before its parent (GDML definition order)."""
        order: list[str] = []

        def visit(name: str) -> None:
            for child in self.placements[name].children:
                visit(child)
            order.append(name)

        visit(WORLD)
        return order

    def scoring(self, name: str) -> dict:
        """How per-copy results are indexed for a volume.

        Geant4 scorers key their results by one copy number, taken ``depth`` levels up
        the volume tree.  We use the nearest level (the volume itself first) that has
        more than one copy.  ``multi_level`` is True when a further ancestor is
        replicated too, in which case results are summed over those outer copies.
        """
        chain = self.ancestors(name)
        replicated = [i for i, n in enumerate(chain) if self.placements[n].n_copies > 1]
        depth = replicated[0] if replicated else 0
        level_name = chain[depth]
        return {
            "depth": depth,
            "level": level_name,
            "n_index": self.placements[level_name].n_copies,
            "multi_level": len(replicated) > 1,
            "grid": self.placements[level_name].grid,
        }

    def n_instances(self, name: str) -> int:
        total = 1
        for n in self.ancestors(name):
            total *= self.placements[n].n_copies
        return total

    def instances(self, name: str) -> Instances:
        if name in self._instances:
            return self._instances[name]
        pl = self.placements[name]
        if pl.parent is None:
            inst = Instances(np.eye(3)[None], np.zeros((1, 3)), np.zeros(1, dtype=int), np.zeros(1, dtype=int))
        else:
            parent = self.instances(pl.parent)
            m, n = len(parent.translations), pl.n_copies
            rot = np.einsum("mij,jk->mik", parent.rotations, pl.rotation)            # (m, 3, 3)
            trans = np.einsum("mij,nj->mni", parent.rotations, pl.translations) + parent.translations[:, None, :]
            copy = np.tile(np.arange(n), m)
            score = copy if n > 1 else np.repeat(parent.score_copy, n)
            inst = Instances(np.repeat(rot, n, axis=0), trans.reshape(m * n, 3), copy, score)
        self._instances[name] = inst
        return inst

    def world_bounds(self, name: str) -> tuple[np.ndarray, np.ndarray]:
        """Axis-aligned bounds in world coordinates over all instances of a volume."""
        inst = self.instances(name)
        half = np.abs(inst.rotations) @ self.placements[name].solid.half_extent()
        return (inst.translations - half).min(axis=0), (inst.translations + half).max(axis=0)

    # -- point location
    def locate(self, points: np.ndarray) -> list[tuple[str, int]]:
        """Deepest volume containing each world point, as (name, own copy number).

        Points outside the world map to ``("", -1)``.
        """
        points = np.atleast_2d(np.asarray(points, dtype=float))
        best_level = np.full(len(points), -1)
        best_name = np.empty(len(points), dtype=object)
        best_name[:] = ""
        best_copy = np.full(len(points), -1)
        for name, pl in self.placements.items():
            inst = self.instances(name)
            for start in range(0, len(inst.translations), 2000):
                rot = inst.rotations[start:start + 2000]
                trans = inst.translations[start:start + 2000]
                local = np.einsum("pmj,mjk->pmk", points[:, None, :] - trans[None, :, :], rot)
                hit = pl.solid.inside(local)                                   # (points, instances)
                which = hit.argmax(axis=1)
                found = hit.any(axis=1) & (pl.level > best_level)
                best_level[found] = pl.level
                best_name[found] = name
                best_copy[found] = inst.copy[start + which[found]]
        return list(zip(best_name.tolist(), best_copy.tolist(), strict=True))

    # -- ray tracing
    def trace(self, origin: Sequence[float], direction: Sequence[float]) -> list[dict]:
        """Ordered segments of a straight ray from ``origin`` until it leaves the world.

        Each segment is ``{volume, copy, score_copy, material, t0, t1, length}`` with
        lengths in mm.  Assumes a geometry without overlaps.
        """
        o = np.asarray(origin, dtype=float)
        d = np.asarray(direction, dtype=float)
        d = d / np.linalg.norm(d)
        world = _intersect(self.placements[WORLD].solid.ray_intervals(o, d), [(0.0, INF)])
        if not world:
            return []
        t_end = world[-1][1]
        clip = [(world[0][0], t_end)]

        starts, ends, owner, level = [], [], [], []
        owners: list[tuple[str, int, int]] = []
        for name, pl in self.placements.items():
            if pl.parent is None:
                continue
            inst = self.instances(name)
            o_local = np.einsum("mj,mjk->mk", o[None, :] - inst.translations, inst.rotations)
            d_local = np.einsum("j,mjk->mk", d, inst.rotations)
            half = pl.solid.half_extent() + TOL
            with np.errstate(divide="ignore", invalid="ignore"):
                t1 = (-half - o_local) / d_local
                t2 = (half - o_local) / d_local
            lo = np.where(np.isnan(t1), -INF, np.minimum(t1, t2))
            hi = np.where(np.isnan(t1), INF, np.maximum(t1, t2))
            parallel_miss = (np.abs(d_local) < 1e-300) & (np.abs(o_local) > half)
            enter, leave = lo.max(axis=1), hi.min(axis=1)
            candidates = np.nonzero((enter < leave) & (leave > 0) & (enter < t_end) & ~parallel_miss.any(axis=1))[0]
            for m in candidates:
                pieces = _intersect(pl.solid.ray_intervals(o_local[m], d_local[m]), clip)
                for a, b in pieces:
                    if b - a > 1e-9:
                        starts.append(a)
                        ends.append(b)
                        owner.append(len(owners))
                        level.append(pl.level)
                if pieces:
                    owners.append((name, int(inst.copy[m]), int(inst.score_copy[m])))

        cuts = np.unique(np.concatenate([[clip[0][0], t_end], starts, ends]))
        segments: list[dict] = []
        if len(cuts) < 2:
            return segments
        mids = (cuts[:-1] + cuts[1:]) / 2.0
        seg_owner = np.full(len(mids), -1)
        if starts:
            a_arr, b_arr = np.asarray(starts), np.asarray(ends)
            lvl, own = np.asarray(level), np.asarray(owner)
            for s in range(0, len(mids), 4000):
                chunk = mids[s:s + 4000, None]
                contains = (chunk > a_arr[None, :]) & (chunk < b_arr[None, :])
                deepest = np.where(contains, lvl[None, :], -1)
                pick = deepest.argmax(axis=1)
                has = contains.any(axis=1)
                seg_owner[s:s + 4000] = np.where(has, own[pick], -1)
        for k in range(len(mids)):
            length = float(cuts[k + 1] - cuts[k])
            if length <= 1e-9:
                continue
            name, copy, score = owners[seg_owner[k]] if seg_owner[k] >= 0 else (WORLD, 0, 0)
            if segments and segments[-1]["volume"] == name and segments[-1]["copy"] == copy \
                    and segments[-1]["score_copy"] == score and abs(segments[-1]["t1"] - cuts[k]) < 1e-9:
                segments[-1]["t1"] = float(cuts[k + 1])
                segments[-1]["length"] += length
                continue
            segments.append({"volume": name, "copy": copy, "score_copy": score,
                             "material": self.placements[name].material,
                             "t0": float(cuts[k]), "t1": float(cuts[k + 1]), "length": length})
        return segments


def path_lengths(segments: Iterable[dict]) -> dict[tuple[str, int], float]:
    """Sum a trace into path length per (volume, score_copy)."""
    out: dict[tuple[str, int], float] = {}
    for seg in segments:
        key = (seg["volume"], seg["score_copy"])
        out[key] = out.get(key, 0.0) + seg["length"]
    return out
