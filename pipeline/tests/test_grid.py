"""Grid geometry on the sphere."""

from __future__ import annotations

import numpy as np
import pytest

from darkmap.atmosphere import EARTH_RADIUS_KM
from darkmap.grid import GeoGrid, great_circle_km


def test_pixel_areas_sum_to_the_sphere() -> None:
    grid = GeoGrid(west=-180.0, north=90.0, pixel_deg=0.5, rows=360, cols=720)
    total = float(np.sum(grid.row_area_km2(np.arange(360, dtype=np.float64))) * grid.cols)
    assert total == pytest.approx(4.0 * np.pi * EARTH_RADIUS_KM**2, rel=1e-12)
    assert grid.wraps


def test_rows_past_a_pole_have_no_area() -> None:
    grid = GeoGrid(west=0.0, north=90.0, pixel_deg=1.0, rows=10, cols=10)
    assert float(grid.row_area_km2(np.array(-3.0))) == 0.0
    assert not grid.wraps


def test_great_circle_across_the_antimeridian_and_along_a_meridian() -> None:
    quarter = np.pi * EARTH_RADIUS_KM / 2.0
    assert float(great_circle_km(np.array(0.0), np.array(90.0), np.array(0.0))) == pytest.approx(quarter)
    across = great_circle_km(np.array(10.0), np.array(10.0), np.array(179.9 - -179.9))
    direct = great_circle_km(np.array(10.0), np.array(10.0), np.array(0.2))
    assert float(across) == pytest.approx(float(direct))


def test_invalid_grids_are_rejected() -> None:
    with pytest.raises(ValueError, match="pole"):
        GeoGrid(west=0.0, north=91.0, pixel_deg=1.0, rows=10, cols=10)
    with pytest.raises(ValueError, match="wider"):
        GeoGrid(west=-180.0, north=10.0, pixel_deg=1.0, rows=10, cols=361)
    with pytest.raises(ValueError, match="positive"):
        GeoGrid(west=0.0, north=10.0, pixel_deg=1.0, rows=0, cols=10)
