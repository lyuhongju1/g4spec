"""The simulation spec: a small declarative schema that compiles to GDML.

A spec is a JSON or YAML document with a world, a list of volumes, a particle source,
a physics list and run settings.  It is meant to be written by an AI agent (or a person)
and checked before any CPU is spent.  See ``g4spec guide`` for the authoring guide.

Conventions
-----------
* Lengths, energies, angles and densities are strings with units (``"10 cm"``).
* Box ``size`` and tube/cone/trd ``length`` are **full** lengths, never half lengths.
* ``position`` is the centre of the volume in its parent's frame.
* ``rotation`` is ``[rx, ry, rz]``: the volume is rotated about the parent's fixed
  x axis, then y, then z (active rotation, R = Rz * Ry * Rx).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import types
import typing
from typing import Annotated, Any, Literal, Optional, Union

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer, ValidationError, WithJsonSchema, model_validator
from pydantic_core import PydanticCustomError

from .issues import Issue, error
from .units import UNITS, QuantityError, format_quantity, parse_quantity, unit_names

SPEC_VERSION = 1
SHAPE_TYPES = ("box", "tube", "sphere", "cone", "trd")
NAME_PATTERN = r"^[A-Za-z][A-Za-z0-9_]*$"


# --------------------------------------------------------------------------- quantities
def _quantity(dimension: str, *, positive: bool = False, non_negative: bool = False):
    spec = UNITS[dimension]

    def _parse(value):
        try:
            x = parse_quantity(value, dimension)
        except QuantityError as exc:
            raise PydanticCustomError(exc.code, "{message}", {"message": str(exc), "hint": exc.hint}) from None
        if positive and not x > 0:
            raise PydanticCustomError(
                "quantity_not_positive", "{message}",
                {"message": f"must be greater than zero, got '{value}'", "hint": None})
        if non_negative and x < 0:
            raise PydanticCustomError(
                "quantity_negative", "{message}",
                {"message": f"must not be negative, got '{value}'", "hint": None})
        return x

    schema = {
        "type": "string",
        "description": f"{dimension.capitalize()} with unit, e.g. '{spec['example']}'. Units: {', '.join(unit_names(dimension))}.",
        "examples": [spec["example"]],
    }
    return Annotated[
        float,
        BeforeValidator(_parse),
        PlainSerializer(lambda x: format_quantity(x, dimension), return_type=str, when_used="json"),
        WithJsonSchema(schema),
    ]


Length = _quantity("length")
PosLength = _quantity("length", positive=True)
NonNegLength = _quantity("length", non_negative=True)
PosEnergy = _quantity("energy", positive=True)
NonNegEnergy = _quantity("energy", non_negative=True)
Angle = _quantity("angle")
NonNegAngle = _quantity("angle", non_negative=True)
PosDensity = _quantity("density", positive=True)

Vec3Length = tuple[Length, Length, Length]
Vec3PosLength = tuple[PosLength, PosLength, PosLength]
Vec3NonNegLength = tuple[NonNegLength, NonNegLength, NonNegLength]
Vec3Angle = tuple[Angle, Angle, Angle]


def _fail(code: str, message: str, hint: str | None = None):
    raise PydanticCustomError(code, "{message}", {"message": message, "hint": hint})


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- shapes
class Box(_Model):
    """Rectangular box centred on the origin."""

    type: Literal["box"]
    size: Vec3PosLength = Field(description="Full lengths along x, y, z.")


class Tube(_Model):
    """Cylinder (optionally hollow, optionally a phi segment) with its axis along local z."""

    type: Literal["tube"]
    rmax: PosLength = Field(description="Outer radius.")
    rmin: NonNegLength = Field(0.0, description="Inner radius; 0 for a solid cylinder.")
    length: PosLength = Field(description="Full length along z.")
    phi_start: Angle = Field(0.0, description="Start angle of the phi segment.")
    phi_delta: Angle = Field(2 * 3.141592653589793, description="Angular span of the phi segment; 360 deg for a full tube.")

    @model_validator(mode="after")
    def _check(self):
        if self.rmin >= self.rmax:
            _fail("shape_invalid", f"tube rmin ({self.rmin} mm) must be smaller than rmax ({self.rmax} mm)")
        if not 0 < self.phi_delta <= 2 * 3.141592653589793 + 1e-12:
            _fail("shape_invalid", "tube phi_delta must be in (0, 360] deg")
        return self


class Sphere(_Model):
    """Sphere or spherical shell centred on the origin."""

    type: Literal["sphere"]
    rmax: PosLength = Field(description="Outer radius.")
    rmin: NonNegLength = Field(0.0, description="Inner radius; 0 for a solid sphere.")

    @model_validator(mode="after")
    def _check(self):
        if self.rmin >= self.rmax:
            _fail("shape_invalid", f"sphere rmin ({self.rmin} mm) must be smaller than rmax ({self.rmax} mm)")
        return self


class Cone(_Model):
    """Cone segment with its axis along local z; radii are given at -length/2 (1) and +length/2 (2)."""

    type: Literal["cone"]
    rmax1: NonNegLength = Field(description="Outer radius at z = -length/2.")
    rmax2: NonNegLength = Field(description="Outer radius at z = +length/2.")
    rmin1: NonNegLength = Field(0.0, description="Inner radius at z = -length/2.")
    rmin2: NonNegLength = Field(0.0, description="Inner radius at z = +length/2.")
    length: PosLength = Field(description="Full length along z.")

    @model_validator(mode="after")
    def _check(self):
        if self.rmax1 <= 0 and self.rmax2 <= 0:
            _fail("shape_invalid", "cone needs rmax1 or rmax2 greater than zero")
        if self.rmin1 > self.rmax1 or self.rmin2 > self.rmax2:
            _fail("shape_invalid", "cone inner radii must not exceed the outer radii")
        if self.rmin1 >= self.rmax1 and self.rmin2 >= self.rmax2:
            _fail("shape_invalid", "cone has zero wall thickness at both ends")
        return self


class Trd(_Model):
    """Trapezoid whose x and y widths change linearly along local z."""

    type: Literal["trd"]
    x1: NonNegLength = Field(description="Full x width at z = -length/2.")
    x2: NonNegLength = Field(description="Full x width at z = +length/2.")
    y1: NonNegLength = Field(description="Full y width at z = -length/2.")
    y2: NonNegLength = Field(description="Full y width at z = +length/2.")
    length: PosLength = Field(description="Full length along z.")

    @model_validator(mode="after")
    def _check(self):
        if self.x1 + self.x2 <= 0 or self.y1 + self.y2 <= 0:
            _fail("shape_invalid", "trd needs a non-zero width in x and in y at one end at least")
        return self


Shape = Annotated[Union[Box, Tube, Sphere, Cone, Trd], Field(discriminator="type")]


# --------------------------------------------------------------------------- pieces
class Repeat(_Model):
    """Place copies of a volume on a regular grid in the parent frame.

    Grid form: ``{count: [nx, ny, nz], pitch: [px, py, pz]}``.
    Line form: ``{count: 50, pitch: "6 mm", axis: z}``.
    Copy number = ix + nx * (iy + ny * iz).
    """

    count: tuple[int, int, int] = Field(description="Number of copies along x, y, z (each >= 1).")
    pitch: Vec3Length = Field(description="Centre-to-centre spacing along x, y, z.")
    anchor: Literal["center", "first"] = Field(
        "center",
        description="'center': the grid is centred on the volume's position. 'first': position is copy 0 and the grid grows along +pitch.",
    )

    @model_validator(mode="before")
    @classmethod
    def _line_form(cls, value):
        if not isinstance(value, dict):
            return value
        value = dict(value)
        count = value.get("count")
        if isinstance(count, int) and not isinstance(count, bool):
            axis = value.pop("axis", None)
            if axis not in ("x", "y", "z"):
                _fail("repeat_axis_missing", "repeat with a single count needs axis: x, y or z",
                      "Example: {count: 50, pitch: '6 mm', axis: z}. For a grid use count: [nx, ny, nz] and pitch: [px, py, pz].")
            pitch = value.get("pitch")
            if isinstance(pitch, (list, tuple)):
                _fail("repeat_shape_mismatch", "repeat with a single count needs a single pitch",
                      "Use pitch: '6 mm' with count: 50, or give both as [x, y, z] lists.")
            i = "xyz".index(axis)
            counts, pitches = [1, 1, 1], [0, 0, 0]
            counts[i], pitches[i] = count, pitch
            value["count"], value["pitch"] = counts, pitches
        elif "axis" in value:
            _fail("repeat_shape_mismatch", "repeat.axis is only used with a single count",
                  "Remove axis, or use the line form {count: N, pitch: '6 mm', axis: z}.")
        return value

    @model_validator(mode="after")
    def _check(self):
        for i, axis in enumerate("xyz"):
            if self.count[i] < 1:
                _fail("repeat_count_invalid", f"repeat.count along {axis} must be at least 1, got {self.count[i]}")
            if self.count[i] > 1 and self.pitch[i] == 0:
                _fail("repeat_pitch_zero", f"repeat has {self.count[i]} copies along {axis} but zero pitch, so they would coincide",
                      f"Set a non-zero pitch along {axis}.")
        return self

    @property
    def n_copies(self) -> int:
        return self.count[0] * self.count[1] * self.count[2]


class Material(_Model):
    """A user-defined material.  Give exactly one of ``composition`` or ``formula``."""

    density: PosDensity
    composition: Optional[dict[str, float]] = Field(
        None, description="Mass fractions keyed by element symbol or material name; must sum to 1. Example: {Pb: 0.6, G4_POLYSTYRENE: 0.4}")
    formula: Optional[dict[str, int]] = Field(
        None, description="Atoms per molecule keyed by element symbol. Example: {H: 2, O: 1}")
    state: Optional[Literal["solid", "liquid", "gas"]] = Field(None, description="Defaults to gas below 0.01 g/cm3, else solid.")

    @model_validator(mode="after")
    def _check(self):
        if (self.composition is None) == (self.formula is None):
            _fail("material_definition_invalid", "give exactly one of 'composition' (mass fractions) or 'formula' (atom counts)")
        if self.composition is not None:
            if not self.composition:
                _fail("material_definition_invalid", "composition is empty")
            if any(f <= 0 for f in self.composition.values()):
                _fail("material_definition_invalid", "composition fractions must be positive")
            total = sum(self.composition.values())
            if abs(total - 1.0) > 1e-3:
                _fail("material_fractions_sum", f"composition mass fractions sum to {total:.6g}, not 1",
                      "Mass fractions must add up to 1. To give atom counts instead, use 'formula'.")
        if self.formula is not None:
            if not self.formula:
                _fail("material_definition_invalid", "formula is empty")
            if any(n <= 0 for n in self.formula.values()):
                _fail("material_definition_invalid", "formula atom counts must be positive integers")
        return self


class World(_Model):
    """The world volume: a box centred on the origin that contains everything."""

    material: str = Field("G4_AIR", description="Material name, e.g. G4_AIR or G4_Galactic (vacuum).")
    size: Vec3PosLength = Field(description="Full lengths along x, y, z.")


class Volume(_Model):
    name: str = Field(pattern=NAME_PATTERN, max_length=64, description="Unique name: letters, digits, underscore; starts with a letter.")
    shape: Shape
    material: str = Field(description="NIST name such as G4_Pb, or a name defined under 'materials'.")
    parent: str = Field("world", description="Name of the enclosing volume. The volume must lie fully inside it.")
    position: Vec3Length = Field((0.0, 0.0, 0.0), description="Centre of the volume in the parent frame.")
    rotation: Vec3Angle = Field((0.0, 0.0, 0.0), description="[rx, ry, rz]: rotate about the parent's x axis, then y, then z.")
    repeat: Optional[Repeat] = None
    sensitive: bool = Field(False, description="Record energy deposits in this volume, per event and per copy.")


class Source(_Model):
    """A particle gun.  One primary particle per event."""

    particle: str = Field(description="Geant4 particle name: e-, e+, mu-, mu+, gamma, pi-, pi+, proton, neutron, ...")
    energy: PosEnergy = Field(description="Kinetic energy.")
    position: Vec3Length = Field(description="Start point in world coordinates.")
    direction: tuple[float, float, float] = Field((0.0, 0.0, 1.0), description="Direction vector; normalised automatically.")
    energy_sigma: NonNegEnergy = Field(0.0, description="Gaussian energy spread (sigma).")
    position_sigma: Vec3NonNegLength = Field((0.0, 0.0, 0.0), description="Gaussian beam-spot sigma along x, y, z.")
    angle_sigma: NonNegAngle = Field(0.0, description="Gaussian angular divergence (sigma) about the direction.")
    isotropic: bool = Field(False, description="Emit uniformly in all directions; 'direction' is then ignored.")

    @model_validator(mode="after")
    def _check(self):
        if not any(self.direction) and not self.isotropic:
            _fail("source_direction_zero", "source.direction must not be the zero vector")
        return self


class Physics(_Model):
    list: str = Field("FTFP_BERT", description="Geant4 reference physics list, optionally with an EM option suffix, e.g. FTFP_BERT_EMZ.")
    production_cut: PosLength = Field(0.7, description="Secondary production threshold (range cut). Geant4's default is 0.7 mm.")


class Run(_Model):
    events: int = Field(100, ge=1, le=100_000_000, description="Number of primary particles to simulate.")
    seed: int = Field(1, ge=1, le=900_000_000, description="Random seed. The same spec and seed reproduce the same results.")


class Spec(_Model):
    spec_version: Literal[1] = 1
    name: str = Field("detector", max_length=80)
    description: str = ""
    materials: dict[str, Material] = Field(default_factory=dict, description="Custom materials by name. NIST materials (G4_*) need no entry.")
    world: World
    volumes: list[Volume] = Field(default_factory=list)
    source: Source
    physics: Physics = Field(default_factory=Physics)
    run: Run = Field(default_factory=Run)

    # ------------------------------------------------------------------ helpers
    def to_dict(self) -> dict[str, Any]:
        """Normalised form: defaults filled in, every quantity in base units."""
        return self.model_dump(mode="json")

    def canonical_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    def spec_hash(self) -> str:
        """SHA-256 of the normalised spec.  Unit spelling and key order do not change it."""
        return hashlib.sha256(self.canonical_json().encode()).hexdigest()

    def geometry_hash(self) -> str:
        geometry = {k: v for k, v in self.to_dict().items() if k in ("materials", "world", "volumes")}
        text = json.dumps(geometry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(text.encode()).hexdigest()

    def volume(self, name: str) -> Volume:
        for v in self.volumes:
            if v.name == name:
                return v
        raise KeyError(name)

    def with_run(self, events: int | None = None, seed: int | None = None) -> "Spec":
        update = {}
        if events is not None:
            update["events"] = events
        if seed is not None:
            update["seed"] = seed
        if not update:
            return self
        data = self.to_dict()
        data["run"].update(update)
        return Spec.model_validate(data)


# --------------------------------------------------------------------------- loading
class _UniqueKeyLoader(yaml.SafeLoader):
    """YAML loader that refuses duplicate mapping keys instead of keeping the last one."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"duplicate key '{key}'", key_node.start_mark)
            seen.add(key)
        return super().construct_mapping(node, deep)


def parse_text(text: str) -> Any:
    """Parse JSON or YAML text (JSON is a subset of YAML)."""
    return yaml.load(text, Loader=_UniqueKeyLoader)


_FIELD_EXAMPLES = {
    "size": "['20 cm', '20 cm', '5 cm']",
    "material": "G4_Pb",
    "shape": "{type: box, size: ['20 cm', '20 cm', '5 cm']}",
    "name": "absorber",
    "world": "{material: G4_AIR, size: ['1 m', '1 m', '2 m']}",
    "source": "{particle: e-, energy: '1 GeV', position: [0, 0, '-50 cm'], direction: [0, 0, 1]}",
    "particle": "e-",
    "energy": "'1 GeV'",
    "position": "[0, 0, '-50 cm']",
    "rmax": "'5 cm'",
    "length": "'10 cm'",
    "density": "'8.28 g/cm3'",
    "count": "[1, 1, 50]",
    "pitch": "[0, 0, '6 mm']",
    "type": "box",
}


_SHAPE_ALIASES = {"cylinder": "tube", "tubs": "tube", "pipe": "tube", "disk": "tube", "disc": "tube", "cube": "box",
                  "cuboid": "box", "slab": "box", "plate": "box", "ball": "sphere", "orb": "sphere", "shell": "sphere",
                  "cons": "cone", "trapezoid": "trd", "wedge": "trd", "pyramid": "trd"}
_FIELD_ALIASES = {
    "radius": "rmax", "r": "rmax", "outer_radius": "rmax", "r_outer": "rmax", "router": "rmax",
    "inner_radius": "rmin", "r_inner": "rmin", "rinner": "rmin",
    "height": "length", "z": "length", "dz": "length (the full length, not the half length)",
    "half_length": "length (the full length, not the half length)", "hz": "length (the full length, not the half length)",
    "thickness": "size for a box (full lengths [x, y, z]) or length for a tube",
    "dimensions": "size", "dims": "size", "half_size": "size (full lengths, not half lengths)",
    "x": "size: [x, y, z]", "y": "size: [x, y, z]", "width": "size: [x, y, z]",
    "pos": "position", "center": "position", "centre": "position", "translation": "position",
    "rot": "rotation", "mat": "material", "mother": "parent", "copies": "repeat", "replicas": "repeat",
    "n": "count", "number": "count", "spacing": "pitch", "step": "pitch", "detector": "sensitive", "active": "sensitive",
    "n_events": "events", "nevents": "events", "num_events": "events", "random_seed": "seed",
    "physics_list": "list", "cut": "production_cut", "range_cut": "production_cut",
    "momentum_direction": "direction", "kinetic_energy": "energy", "type": "particle" ,
    "geometry": "volumes", "detectors": "volumes", "gun": "source", "beam": "source", "particle_gun": "source",
}


def _resolve(tp: Any, key: Any) -> Any:
    """Follow one location step through a type annotation; return the next annotation or None."""
    origin = typing.get_origin(tp)
    if origin is Annotated:
        return _resolve(typing.get_args(tp)[0], key)
    if origin in (Union, types.UnionType):
        arms = [a for a in typing.get_args(tp) if a is not type(None)]
        for arm in arms:  # discriminator tag
            if isinstance(arm, type) and issubclass(arm, BaseModel) and "type" in arm.model_fields:
                if key in typing.get_args(arm.model_fields["type"].annotation):
                    return arm
        for arm in arms:
            found = _resolve(arm, key)
            if found is not None:
                return found
        return None
    if isinstance(tp, type) and issubclass(tp, BaseModel):
        if isinstance(key, str) and key in tp.model_fields:
            return tp.model_fields[key].annotation
        return None
    if origin in (list, tuple) and isinstance(key, int):
        args = typing.get_args(tp)
        return args[0] if args else None
    if origin is dict and isinstance(key, str):
        args = typing.get_args(tp)
        return args[1] if len(args) == 2 else None
    return None


def _model_at(loc: tuple) -> type[BaseModel] | None:
    tp: Any = Spec
    for key in loc:
        tp = _resolve(tp, key)
        if tp is None:
            return None
    while typing.get_origin(tp) is Annotated:
        tp = typing.get_args(tp)[0]
    if typing.get_origin(tp) in (Union, types.UnionType):
        models = [a for a in typing.get_args(tp) if isinstance(a, type) and issubclass(a, BaseModel)]
        tp = models[0] if len(models) == 1 else None
    return tp if isinstance(tp, type) and issubclass(tp, BaseModel) else None


def format_path(loc: tuple) -> str:
    """('volumes', 2, 'shape', 'box', 'size', 1) -> 'volumes[2].shape.size[1]'."""
    parts: list[str] = []
    previous = None
    for item in loc:
        if isinstance(item, int):
            parts.append(f"[{item}]")
        elif previous == "shape" and item in SHAPE_TYPES:
            pass  # discriminator tag, not a real key
        else:
            parts.append(("." if parts else "") + str(item))
        previous = item
    return "".join(parts)


def _issue_from_pydantic(err: dict) -> Issue:
    import difflib

    loc = tuple(err.get("loc", ()))
    path = format_path(loc)
    kind = err.get("type", "invalid")
    ctx = err.get("ctx") or {}
    message, hint = err.get("msg", "invalid value"), None
    field = next((x for x in reversed(loc) if isinstance(x, str)), "")

    if "message" in ctx:  # one of ours
        message, hint = ctx["message"], ctx.get("hint")
    elif kind == "missing" and loc and isinstance(loc[-1], int):
        message = f"'{field}' must be a list of exactly 3 values [x, y, z]; value {loc[-1] + 1} is missing"
        path = format_path(loc[:-1])
    elif kind == "missing":
        message = f"required field '{field}' is missing"
        example = _FIELD_EXAMPLES.get(field)
        hint = f"Add {field}: {example}" if example else f"Add '{field}'."
    elif kind == "extra_forbidden":
        message = f"unknown field '{field}'"
        model = _model_at(loc[:-1])
        if model is not None:
            allowed = list(model.model_fields)
            if model is Repeat:
                allowed.append("axis")
            alias = _FIELD_ALIASES.get(field.lower())
            close = difflib.get_close_matches(field, allowed, n=1, cutoff=0.6)
            if alias and alias.split(" ")[0].rstrip(":") in allowed:
                hint = f"Use {alias}. "
            elif close:
                hint = f"Did you mean '{close[0]}'? "
            else:
                hint = ""
            hint += f"Fields allowed here: {', '.join(allowed)}."
    elif kind == "union_tag_not_found":
        message = "shape needs a 'type'"
        hint = f"Use one of: {', '.join(SHAPE_TYPES)}. Example: {_FIELD_EXAMPLES['shape']}"
    elif kind == "union_tag_invalid":
        tag = str(ctx.get("tag"))
        message = f"unknown shape type '{tag}'"
        guess = _SHAPE_ALIASES.get(tag.lower()) or next(iter(difflib.get_close_matches(tag, SHAPE_TYPES, n=1, cutoff=0.6)), None)
        hint = (f"Use '{guess}'. " if guess else "") + f"Supported shapes: {', '.join(SHAPE_TYPES)}."
    elif kind in ("tuple_type", "too_short", "too_long"):
        message = f"'{field}' must be a list of exactly 3 values [x, y, z]"
    elif kind == "string_pattern_mismatch" and field == "name":
        message = f"name {err.get('input')!r} is not allowed"
        hint = "Names start with a letter and contain only letters, digits and underscores."
    return error("SPEC_" + kind.upper(), path, message, hint)


def read_source(source: Any) -> tuple[Optional[dict], list[Issue]]:
    """Turn a dict, JSON/YAML text or file path into the raw spec mapping."""
    data = source
    is_path = isinstance(source, pathlib.Path)
    if isinstance(source, str) and "\n" not in source:
        stripped = source.strip()
        is_path = stripped.lower().endswith((".yaml", ".yml", ".json")) or (
            not stripped.startswith(("{", "[")) and pathlib.Path(stripped).is_file())
    if is_path:
        path = pathlib.Path(str(source).strip())
        try:
            data = path.read_text()
        except OSError as exc:
            return None, [error("SPEC_FILE_UNREADABLE", "", f"cannot read spec file '{path}': {exc.strerror or exc}")]
    if isinstance(data, str):
        try:
            data = parse_text(data)
        except yaml.YAMLError as exc:
            mark = getattr(exc, "problem_mark", None)
            where = f" (line {mark.line + 1}, column {mark.column + 1})" if mark else ""
            problem = getattr(exc, "problem", None) or str(exc)
            return None, [error("SPEC_SYNTAX", "", f"spec is not valid JSON/YAML{where}: {problem}",
                                "Quote strings that contain ':' or '#', and check brackets and indentation.")]
    if not isinstance(data, dict):
        return None, [error("SPEC_NOT_A_MAPPING", "", f"the spec must be a mapping with keys such as 'world', 'volumes', 'source'; got {type(data).__name__}",
                            "Run `g4spec examples sampling_calorimeter` for a complete example.")]
    return data, []


def load_spec(source: Any) -> tuple[Optional[Spec], list[Issue]]:
    """Parse and schema-check a spec.

    ``source`` may be a dict, JSON/YAML text, or a path to a ``.json``/``.yaml`` file.
    Returns ``(spec, issues)``; ``spec`` is ``None`` when the document does not fit the schema.
    Geometry and physics checks are done separately by :func:`g4spec.validate.validate`.
    """
    data, issues = read_source(source)
    if data is None:
        return None, issues
    try:
        return Spec.model_validate(data), []
    except ValidationError as exc:
        issues = [_issue_from_pydantic(e) for e in exc.errors()]
        # Several errors on one path (union arms) add noise; keep the first per path.
        seen, unique = set(), []
        for issue in issues:
            key = (issue.path, issue.code)
            if key not in seen:
                seen.add(key)
                unique.append(issue)
        return None, unique


def json_schema() -> dict[str, Any]:
    """JSON Schema of the spec, for editors and for agents that want the formal contract."""
    return Spec.model_json_schema()
