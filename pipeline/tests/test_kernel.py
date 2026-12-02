"""The physics of the point-spread function, checked against things known independently."""

from __future__ import annotations

import numpy as np
import pytest

from darkmap.atmosphere import Atmosphere, Emission, aerosol_phase, rayleigh_phase
from darkmap.kernel import KernelTable, zenith_kernel


def test_phase_functions_integrate_to_one_over_the_sphere() -> None:
    angle = np.linspace(0.0, np.pi, 200_001)
    solid = 2.0 * np.pi * np.sin(angle)
    assert np.trapezoid(rayleigh_phase(np.cos(angle)) * solid, angle) == pytest.approx(1.0, abs=1e-6)
    assert np.trapezoid(aerosol_phase(angle) * solid, angle) == pytest.approx(1.0, abs=0.01)


def test_clear_air_optical_depth_matches_a_standard_v_band_atmosphere() -> None:
    depth = float(Atmosphere().vertical_optical_depth(np.array(100.0)))
    extinction_mag = 2.5 * np.log10(np.e) * depth
    # Clean sea-level sites measure roughly 0.2-0.4 mag per airmass in V.
    assert 0.2 < extinction_mag < 0.4


def test_brightness_falls_with_distance_everywhere() -> None:
    distance = np.geomspace(0.01, 300.0, 200)
    assert np.all(np.diff(zenith_kernel(distance)) < 0.0)


def test_mid_range_follows_walkers_law() -> None:
    # Walker (1977) measured brightness falling as distance^-2.5 between about 10 and 100 km.
    kernel = zenith_kernel(np.array([15.0, 60.0]))
    slope = np.log(kernel[1] / kernel[0]) / np.log(60.0 / 15.0)
    assert -3.0 < slope < -2.2


def test_curvature_makes_the_far_field_fall_faster_than_the_mid_range() -> None:
    kernel = zenith_kernel(np.array([20.0, 40.0, 150.0, 300.0]))
    mid = np.log(kernel[1] / kernel[0]) / np.log(2.0)
    far = np.log(kernel[3] / kernel[2]) / np.log(2.0)
    assert far < mid - 1.0


def test_next_to_the_source_brightness_matches_the_closed_form() -> None:
    # Molecules only, Lambertian source, no extinction over a few metres:
    # k(D) = σ · 3/(16π) · ∫ (h/s³)(1 + h²/s²) dh = 5σ / (16π D), with s² = D² + h².
    air = Atmosphere(clarity=0.0)
    kernel = zenith_kernel(np.array([0.01, 0.02]), air, Emission(direct=0.0))
    assert kernel[0] / kernel[1] == pytest.approx(2.0, rel=0.01)
    assert kernel[0] * 0.01 == pytest.approx(5.0 * air.rayleigh_km / (16.0 * np.pi), rel=0.02)


def test_hazier_air_brightens_nearby_and_dims_far_away() -> None:
    # More aerosol scatters more light overhead but also blocks the long low paths;
    # in this model the two effects cross a few kilometres from the source.
    near, far = np.array([1.0]), np.array([250.0])
    clear, hazy = Atmosphere(clarity=1.0), Atmosphere(clarity=3.0)
    assert zenith_kernel(near, hazy) > zenith_kernel(near, clear)
    assert zenith_kernel(far, hazy) < zenith_kernel(far, clear)


def test_zero_or_negative_distance_is_rejected() -> None:
    with pytest.raises(ValueError, match="positive"):
        zenith_kernel(np.array([0.0, 1.0]))


def test_table_interpolates_the_integral_and_cuts_off() -> None:
    table = KernelTable()
    probe = np.array([0.37, 4.2, 61.0, 288.0])
    np.testing.assert_allclose(table(probe), zenith_kernel(probe), rtol=2e-3)
    assert table(np.array([300.1]))[0] == 0.0
    assert table(np.array([0.001]))[0] == table(np.array([table.min_km]))[0]
