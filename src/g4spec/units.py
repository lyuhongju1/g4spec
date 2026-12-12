"""Unit-checked quantities.

Every dimensional number in a spec is written as a string with a unit, for example
``"10 cm"`` or ``"1.5 GeV"``.  Bare numbers are rejected (a missing unit is the most
common silent error in hand-written Geant4 geometry); the one exception is ``0``.

Internally everything is stored in Geant4's base units: mm, MeV, rad, g/cm3.
"""
from __future__ import annotations

import difflib
import math
import re

__all__ = ["UNITS", "QuantityError", "parse_quantity", "format_quantity", "unit_names"]

UNITS: dict[str, dict] = {
    "length": {
        "base": "mm",
        "example": "10 cm",
        "units": {"nm": 1e-6, "um": 1e-3, "µm": 1e-3, "μm": 1e-3, "mm": 1.0, "cm": 10.0, "m": 1000.0, "km": 1.0e6},
    },
    "energy": {
        "base": "MeV",
        "example": "1 GeV",
        "units": {"eV": 1e-6, "keV": 1e-3, "MeV": 1.0, "GeV": 1.0e3, "TeV": 1.0e6},
    },
    "angle": {
        "base": "rad",
        "example": "90 deg",
        "units": {"rad": 1.0, "mrad": 1e-3, "deg": math.pi / 180.0},
    },
    "density": {
        "base": "g/cm3",
        "example": "8.28 g/cm3",
        "units": {"g/cm3": 1.0, "mg/cm3": 1e-3, "kg/m3": 1e-3},
    },
}

_NUMBER = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
_QUANTITY_RE = re.compile(rf"^\s*({_NUMBER})\s*\*?\s*([^\s\d+\-.*][^\s*]*)\s*$")
_BARE_RE = re.compile(rf"^\s*({_NUMBER})\s*$")


class QuantityError(ValueError):
    """A quantity could not be parsed.  ``code`` is stable and machine readable."""

    def __init__(self, code: str, message: str, hint: str | None = None):
        super().__init__(message)
        self.code = code
        self.hint = hint


def unit_names(dimension: str) -> list[str]:
    """ASCII unit names accepted for a dimension, smallest first."""
    units = UNITS[dimension]["units"]
    return [u for u, _ in sorted(units.items(), key=lambda kv: kv[1]) if u.isascii()]


def _a(word: str) -> str:
    return ("an " if word[0] in "aeiou" else "a ") + word


def _dimension_of(unit: str) -> str | None:
    for dim, spec in UNITS.items():
        if unit in spec["units"]:
            return dim
    return None


def _suggest_unit(unit: str, dimension: str) -> str | None:
    units = UNITS[dimension]["units"]
    for candidate in units:
        if candidate.lower() == unit.lower():
            return candidate
    close = difflib.get_close_matches(unit, list(units), n=1, cutoff=0.6)
    return close[0] if close else None


def parse_quantity(value, dimension: str) -> float:
    """Convert ``value`` (e.g. ``"10 cm"``) to a float in the base unit of ``dimension``."""
    spec = UNITS[dimension]
    example = spec["example"]
    allowed = ", ".join(unit_names(dimension))

    if isinstance(value, bool):
        raise QuantityError("unit_missing", f"expected {_a(dimension)} such as '{example}', got {value!r}")
    if isinstance(value, (int, float)):
        if value == 0:
            return 0.0
        raise QuantityError(
            "unit_missing",
            f"{dimension} needs a unit: got the bare number {value!r}",
            f"Write it as a string with a unit, e.g. '{value} {spec['base']}'. Allowed units: {allowed}.",
        )
    if not isinstance(value, str):
        raise QuantityError("unit_missing", f"expected {_a(dimension)} such as '{example}', got {type(value).__name__}")

    text = value.replace("^", "").strip()
    bare = _BARE_RE.match(text)
    if bare:
        number = float(bare.group(1))
        if number == 0:
            return 0.0
        raise QuantityError(
            "unit_missing",
            f"{dimension} needs a unit: got '{value}'",
            f"Add a unit, e.g. '{text} {spec['base']}'. Allowed units: {allowed}.",
        )
    match = _QUANTITY_RE.match(text)
    if not match:
        raise QuantityError(
            "quantity_unparsable",
            f"cannot read '{value}' as {_a(dimension)}",
            f"Use '<number> <unit>', e.g. '{example}'. Allowed units: {allowed}.",
        )
    number, unit = float(match.group(1)), match.group(2)
    if not math.isfinite(number):
        raise QuantityError("quantity_unparsable", f"'{value}' is not a finite {dimension}")
    if unit in spec["units"]:
        return number * spec["units"][unit]

    other = _dimension_of(unit)
    if other is not None:
        raise QuantityError(
            "unit_wrong_dimension",
            f"expected {_a(dimension)} but '{value}' is {_a(other)}",
            f"Allowed units here: {allowed}.",
        )
    suggestion = _suggest_unit(unit, dimension)
    hint = f"Allowed units: {allowed}."
    if suggestion:
        hint = f"Did you mean '{match.group(1)} {suggestion}'? Units are case sensitive. " + hint
    else:
        for other_dim, other_spec in UNITS.items():
            for candidate in other_spec["units"]:
                if candidate.lower() == unit.lower():
                    raise QuantityError(
                        "unit_wrong_dimension",
                        f"expected {_a(dimension)} but '{value}' looks like {_a(other_dim)} ('{candidate}')",
                        hint)
    raise QuantityError("unit_unknown", f"unknown unit '{unit}' in '{value}'", hint)


def format_quantity(value: float, dimension: str) -> str:
    """Canonical text form in the base unit; round-trips exactly through ``parse_quantity``."""
    return f"{float(value)!r} {UNITS[dimension]['base']}"
