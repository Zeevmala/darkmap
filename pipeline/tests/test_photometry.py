"""Units and the Bortle mapping."""

from __future__ import annotations

import numpy as np
import pytest

from darkmap.photometry import (
    NATURAL_SKY_MAG,
    NATURAL_SKY_MCD_M2,
    bortle_class,
    mag_from_mcd,
    mcd_from_mag,
    total_mag,
)


def test_units_round_trip_and_match_the_published_natural_sky() -> None:
    mags = np.array([16.0, 19.5, 22.0])
    np.testing.assert_allclose(mag_from_mcd(mcd_from_mag(mags)), mags)
    assert pytest.approx(0.174, abs=0.004) == NATURAL_SKY_MCD_M2


def test_no_artificial_light_reads_the_natural_sky_and_class_one() -> None:
    assert float(total_mag(np.array(0.0))) == pytest.approx(NATURAL_SKY_MAG)
    assert float(bortle_class(total_mag(np.array(0.0)))) == 1.0
    assert float(bortle_class(total_mag(np.array(0.02 * NATURAL_SKY_MCD_M2)))) == 2.0


def test_doubling_the_sky_costs_three_quarters_of_a_magnitude() -> None:
    assert float(total_mag(np.array(NATURAL_SKY_MCD_M2))) == pytest.approx(NATURAL_SKY_MAG - 0.7526, abs=1e-3)


def test_bortle_classes_run_from_one_to_eight() -> None:
    mags = np.array([22.0, 21.95, 21.8, 21.0, 20.0, 19.2, 18.5, 17.0])
    np.testing.assert_array_equal(bortle_class(mags), np.arange(1.0, 9.0))
