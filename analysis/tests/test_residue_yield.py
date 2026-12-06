import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from residue_yield.boudewyn import biomass, proportions  # noqa: E402
from residue_yield.coefficients import (  # noqa: E402
    COMPONENTS,
    coefficients,
    recoverable,
    recoverable_of_dict,
    waste_coefficient,
)

PINE = ("BC", 14, "PINU", "CON")


@pytest.mark.parametrize("vol", [50, 150, 300, 500, 900])
def test_proportions_sum_to_one(vol):
    assert sum(proportions(*PINE, vol)) == pytest.approx(1.0, abs=1e-9)


@pytest.mark.parametrize("vol", [150, 300, 500])
def test_components_nonnegative_and_sum_to_total(vol):
    b = biomass(*PINE, vol)
    parts = [b.merch_stemwood, b.nonmerch_stemwood, b.sapling_stemwood, b.bark, b.branches, b.foliage]
    assert all(x >= 0 for x in parts)
    assert sum(parts) == pytest.approx(b.total)


def test_residue_never_exceeds_whole_tree():
    for vol in (150, 300, 500):
        c = coefficients(*PINE, vol)
        b = biomass(*PINE, vol)
        assert c.residue * vol <= b.total - c.merch_stemwood * vol + 1e-9  # hauled section only; merch stumps/tops are residue


def test_merch_density_plausible():
    # merchantable stemwood odt/m3 must look like a wood basic density
    for vol in (150, 300, 500):
        assert 0.30 < coefficients(*PINE, vol).merch_stemwood < 0.60


def test_residue_per_m3_falls_with_volume():
    r = [coefficients(*PINE, v).residue for v in (150, 300, 500)]
    assert r[0] > r[1] > r[2]


def test_zero_volume_gives_zero():
    assert biomass(*PINE, 0).total == 0


def test_variety_must_match():
    with pytest.raises(KeyError):
        coefficients("BC", 14, "PINU", "NOPE", 300)


def test_waste_units_round_trip():
    # 30 m3/ha waste, 300 m3/ha harvest, 0.4 odt/m3 -> 0.04 odt per m3 harvested
    assert waste_coefficient(30, 300, 0.4) == pytest.approx(0.04)


def test_recoverable_bounds():
    c = coefficients(*PINE, 300)
    assert recoverable(c, 0, 1, include_foliage=True) == pytest.approx(c.residue - c.merch_stumps)  # stumps never recoverable
    assert recoverable(c, 1, 1) == 0
    assert recoverable(c, 0.3, 0.5) < c.residue
    assert set(COMPONENTS) <= set(c.as_dict())


CASES = [("PSEU", "MEN", 14, 250.0), ("PINU", "CON", 14, 120.0), ("PICE", "GLA", 9, 180.0), ("TSUG", "HET", 13, 450.0),
         ("THUJ", "PLI", 13, 300.0), ("PICE", "MAR", 4, 90.0)]


@pytest.mark.parametrize("genus,species,ez,vol", CASES)
def test_merchantable_mass_conserved(genus, species, ez, vol):
    """Hauled wood + merch tops + stump wood = Boudewyn b_m; stumps carry their bark on top."""
    b = biomass("BC", ez, genus, species, vol)
    c = coefficients("BC", ez, genus, species, vol)
    stump_wood = c.merch_stumps * vol / (1 + b.bark / b.stemwood)
    assert (c.merch_stemwood + c.merch_tops) * vol + stump_wood == pytest.approx(b.merch_stemwood, rel=1e-6)


def test_zero_volume_rejected():
    with pytest.raises(ValueError):
        coefficients("BC", 14, "PSEU", "MEN", 0.0)


@pytest.mark.parametrize("genus,species,ez,vol", CASES)
def test_stumps_not_recoverable(genus, species, ez, vol):
    c = coefficients("BC", ez, genus, species, vol)
    assert c.merch_stumps > 0
    assert recoverable(c, 0.0, 1.0) == pytest.approx(c.residue - c.foliage - c.merch_stumps)
    d = c.as_dict() | {"waste": 0.0}
    assert recoverable_of_dict(d, 0.0, 1.0) == pytest.approx(recoverable(c, 0.0, 1.0))


@pytest.mark.parametrize("genus,species,ez", [("TSUG", "HET", 13), ("PINU", "CON", 14), ("PICE", "GLA", 13)])
@pytest.mark.parametrize("edge", [150.0, 250.0, 400.0])
def test_calibration_has_no_steps(genus, species, ez, edge):
    """Interpolated calibration: residue per m3 changes smoothly across the old volume-class edges."""
    lo, hi = (coefficients("BC", ez, genus, species, edge + d) for d in (-0.1, 0.1))
    assert abs(hi.residue - lo.residue) / lo.residue < 0.01
