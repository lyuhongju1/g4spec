import math

import pytest

from g4spec.units import QuantityError, format_quantity, parse_quantity


@pytest.mark.parametrize("text, dimension, expected", [
    ("10 cm", "length", 100.0), ("2.5mm", "length", 2.5), ("1e3 um", "length", 1.0), ("300 µm", "length", 0.3),
    (".5 m", "length", 500.0), ("-5 cm", "length", -50.0), ("10*cm", "length", 100.0), (0, "length", 0.0),
    ("0", "length", 0.0), (0.0, "length", 0.0), ("1 GeV", "energy", 1000.0), ("661.7 keV", "energy", 0.6617),
    ("90 deg", "angle", math.pi / 2), ("1 mrad", "angle", 1e-3), ("8.28 g/cm3", "density", 8.28),
    ("8.28 g/cm^3", "density", 8.28), ("1000 kg/m3", "density", 1.0),
])
def test_parse(text, dimension, expected):
    assert parse_quantity(text, dimension) == pytest.approx(expected, rel=1e-14, abs=1e-300)


@pytest.mark.parametrize("value, dimension, code", [
    (10, "length", "unit_missing"),            # the classic silent error: a bare number
    ("10", "length", "unit_missing"),
    (True, "length", "unit_missing"),
    ("10 gev", "energy", "unit_unknown"),      # units are case sensitive, with a suggestion
    ("10 GeV", "length", "unit_wrong_dimension"),
    ("10 gev", "length", "unit_wrong_dimension"),
    ("10 furlong", "length", "unit_unknown"),
    ("ten cm", "length", "quantity_unparsable"),
    ("10 cm cm", "length", "quantity_unparsable"),
    ("nan cm", "length", "quantity_unparsable"),
    ("inf cm", "length", "quantity_unparsable"),
])
def test_reject(value, dimension, code):
    with pytest.raises(QuantityError) as exc:
        parse_quantity(value, dimension)
    assert exc.value.code == code


def test_hint_suggests_the_fix():
    with pytest.raises(QuantityError) as exc:
        parse_quantity("10 gev", "energy")
    assert "10 GeV" in exc.value.hint
    with pytest.raises(QuantityError) as exc:
        parse_quantity(25, "length")
    assert "25 mm" in exc.value.hint


@pytest.mark.parametrize("value, dimension", [(123.456, "length"), (1e-7, "energy"), (math.pi / 3, "angle"), (0.1 + 0.2, "density")])
def test_canonical_text_round_trips_exactly(value, dimension):
    assert parse_quantity(format_quantity(value, dimension), dimension) == value
