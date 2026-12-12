"""The pure-Python geometry engine, checked against brute force.

Agreement with Geant4 itself is tested in test_geant4.py.
"""
import math

import numpy as np
import pytest

from g4spec.geometry import (BoxSolid, ConeSolid, GeometryModel, SphereSolid, TrdSolid, TubeSolid, copy_translations,
                             gdml_rotation, path_lengths, rotation_matrix)
from g4spec.spec import load_spec

from conftest import ZOO, box, world

SOLIDS = {
    "box": BoxSolid([30, 50, 20]),
    "tube": TubeSolid(40, 0, 60),
    "tube_hollow": TubeSolid(40, 25, 60),
    "tube_wedge_small": TubeSolid(40, 10, 60, 0.3, 1.2),
    "tube_wedge_big": TubeSolid(40, 10, 60, -0.5, 4.5),
    "sphere": SphereSolid(35),
    "shell": SphereSolid(35, 30),
    "cone": ConeSolid(10, 40, 0, 0, 50),
    "cone_hollow": ConeSolid(20, 40, 5, 30, 50),
    "cone_apex": ConeSolid(0, 40, 0, 0, 50),
    "trd": TrdSolid(20, 60, 40, 10, 50),
}


@pytest.mark.parametrize("name", SOLIDS)
def test_surface_and_hull_points_lie_on_the_solid(name):
    solid = SOLIDS[name]
    rng = np.random.default_rng(1)
    assert np.abs(solid.sdf(solid.surface_points(2000, rng))).max() < 1e-9
    assert solid.sdf(solid.hull_points()).max() < 1e-9


@pytest.mark.parametrize("name", SOLIDS)
def test_volume_formula_matches_monte_carlo(name):
    solid = SOLIDS[name]
    rng = np.random.default_rng(2)
    h = solid.half_extent()
    n = 600_000
    inside = solid.inside(rng.uniform(-1, 1, size=(n, 3)) * h)
    fraction = inside.mean()
    sigma = math.sqrt(fraction * (1 - fraction) / n)
    assert abs(fraction - solid.volume() / (8 * np.prod(h))) <= 4.5 * sigma + 1e-12


@pytest.mark.parametrize("name", SOLIDS)
def test_analytic_ray_intersections_match_dense_sampling(name):
    solid = SOLIDS[name]
    rng = np.random.default_rng(3)
    h = solid.half_extent()
    ts = np.linspace(-400, 400, 80_001)
    step = ts[1] - ts[0]
    for k in range(150):
        o = rng.uniform(-1.5, 1.5, 3) * h
        d = rng.normal(size=3)
        if k % 6 == 0:  # axis-parallel rays exercise the degenerate branches
            d = np.eye(3)[rng.integers(3)] * rng.choice([-1, 1])
        d /= np.linalg.norm(d)
        numeric = solid.inside(o + ts[:, None] * d).sum() * step
        intervals = solid.ray_intervals(o, d)
        analytic = sum(b - a for a, b in intervals)
        assert abs(numeric - analytic) < 2.5 * step * max(1, len(intervals))


def test_rotation_convention():
    # [rx, ry, rz]: about fixed x, then y, then z.  A tube along z laid along x, then along y.
    z = np.array([0.0, 0.0, 1.0])
    assert rotation_matrix(0, math.pi / 2, 0) @ z == pytest.approx([1, 0, 0], abs=1e-15)
    assert rotation_matrix(math.pi / 2, 0, 0) @ z == pytest.approx([0, -1, 0], abs=1e-15)
    assert rotation_matrix(0, math.pi / 2, math.pi / 2) @ z == pytest.approx([0, 1, 0], abs=1e-15)


def test_gdml_rotation_reproduces_the_matrix():
    """Geant4's GDML reader builds Rz(z)Ry(y)Rx(x) and places the daughter with its inverse."""
    def rx(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])

    def ry(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])

    def rz(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])

    rng = np.random.default_rng(4)
    for k in range(500):
        angles = rng.uniform(-math.pi, math.pi, 3)
        if k % 5 == 0:
            angles[1] = rng.choice([-1, 1]) * math.pi / 2   # gimbal lock
        target = rotation_matrix(*angles)
        gx, gy, gz = gdml_rotation(target)
        assert np.linalg.inv(rz(gz) @ ry(gy) @ rx(gx)) == pytest.approx(target, abs=1e-12)
    assert gdml_rotation(np.eye(3)) == (0.0, 0.0, 0.0)


def test_copy_numbering_and_anchor():
    spec, _ = load_spec(world([
        box("a", ["1 cm"] * 3, ["10 cm", 0, 0], repeat={"count": [3, 2, 2], "pitch": ["2 cm", "3 cm", "4 cm"]}),
        box("b", ["1 cm"] * 3, [0, 0, "50 cm"], repeat={"count": 4, "pitch": "2 cm", "axis": "z", "anchor": "first"}),
    ]))
    a, b = copy_translations(spec.volumes[0]), copy_translations(spec.volumes[1])
    assert len(a) == 12
    assert a.mean(axis=0) == pytest.approx([100, 0, 0])            # centred on position
    assert a[1] - a[0] == pytest.approx([20, 0, 0])                # x runs fastest
    assert a[3] - a[0] == pytest.approx([0, 30, 0])                # then y: copy = ix + nx*(iy + ny*iz)
    assert a[6] - a[0] == pytest.approx([0, 0, 40])
    assert b[:, 2] == pytest.approx([500, 520, 540, 560])          # 'first': position is copy 0


def test_scoring_index_uses_nearest_replicated_level():
    spec, _ = load_spec(ZOO)
    model = GeometryModel(spec)
    assert model.scoring("layer") == {"depth": 0, "level": "layer", "n_index": 12, "multi_level": False, "grid": (1, 1, 12)}
    assert model.scoring("board")["depth"] == 1 and model.scoring("board")["level"] == "module"
    assert model.scoring("pad")["depth"] == 0 and model.scoring("pad")["multi_level"]
    assert model.scoring("pellet") == {"depth": 0, "level": "pellet", "n_index": 1, "multi_level": False, "grid": (1, 1, 1)}
    assert model.n_instances("pad") == 54 and model.n_instances("board") == 6


def test_trace_agrees_with_point_location():
    """Two independent code paths: analytic ray segments versus inside() tests along the ray."""
    spec, _ = load_spec(ZOO)
    model = GeometryModel(spec)
    rng = np.random.default_rng(5)
    checked = 0
    for _ in range(100):
        origin = rng.uniform(-600, 600, 3)
        direction = rng.normal(size=3)
        direction /= np.linalg.norm(direction)
        segments = model.trace(origin, direction)
        assert segments[0]["t0"] == 0 and all(a["t1"] == pytest.approx(b["t0"]) for a, b in zip(segments, segments[1:], strict=False))
        end = origin + direction * segments[-1]["t1"]
        assert np.abs(end).max() == pytest.approx(1000.0)          # the ray stops at the world boundary
        mids = np.array([origin + direction * (s["t0"] + s["t1"]) / 2 for s in segments if s["length"] > 1e-3])
        located = model.locate(mids)
        expected = [(s["volume"], s["copy"]) for s in segments if s["length"] > 1e-3]
        assert located == expected
        checked += len(expected)
    assert checked > 150


def test_trace_through_a_layer_stack(calo):
    spec, _ = load_spec(calo)
    model = GeometryModel(spec)
    lengths = path_lengths(model.trace([0, 0, -100], [0, 0, 1]))
    assert lengths[("world", 0)] == pytest.approx(300.0)
    for layer in range(50):
        assert lengths[("absorber", layer)] == pytest.approx(2.0)
        assert lengths[("scintillator", layer)] == pytest.approx(4.0)
    slanted = path_lengths(model.trace([0, 0, -100], [math.sin(0.2), 0, math.cos(0.2)]))
    assert slanted[("absorber", 0)] == pytest.approx(2.0 / math.cos(0.2))
