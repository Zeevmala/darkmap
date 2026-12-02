"""The banded convolution against a direct sum over sources, and its edge cases."""

from __future__ import annotations

from itertools import pairwise

import numpy as np
import pytest
from numpy.typing import NDArray

from darkmap.grid import GeoGrid, great_circle_km
from darkmap.kernel import KernelTable
from darkmap.propagate import Band, band_kernel, plan_bands, propagate

TABLE = KernelTable()
PIXEL = 1.0 / 30.0  # 2 arc-minutes: coarse enough to brute-force, fine enough to resolve the kernel


def direct_sum(radiance: NDArray[np.float64], grid: GeoGrid, row: int, col: int) -> float:
    """Brightness at one pixel by summing every other pixel with exact distances (no self term)."""
    rows = np.arange(grid.rows, dtype=np.float64).reshape(-1, 1)
    cols = np.arange(grid.cols, dtype=np.float64).reshape(1, -1)
    delta_lon = (cols - col) * grid.pixel_deg
    distance = great_circle_km(grid.row_latitude(np.array(float(row))), grid.row_latitude(rows), delta_lon)
    weight = np.where(distance > 0, TABLE(np.maximum(distance, TABLE.min_km)) * grid.row_area_km2(rows), 0.0)
    return float(np.sum(radiance * weight))


@pytest.mark.parametrize("north", [3.0, 48.0, 68.0, -55.0])
def test_matches_a_direct_sum_at_any_latitude(north: float) -> None:
    grid = GeoGrid(west=10.0, north=north, pixel_deg=PIXEL, rows=150, cols=180)
    rng = np.random.default_rng(7)
    radiance = np.zeros((grid.rows, grid.cols))
    lit = rng.integers(0, [grid.rows, grid.cols], size=(40, 2))
    radiance[lit[:, 0], lit[:, 1]] = rng.uniform(1.0, 50.0, size=40)
    result = propagate(radiance, grid, TABLE, max_distance_error=0.005)
    for row, col in [(5, 90), (75, 20), (149, 170), (40, 100)]:
        if radiance[row, col] > 0:
            continue
        assert float(result[row, col]) == pytest.approx(direct_sum(radiance, grid, row, col), rel=0.02)


def test_a_source_lights_both_sides_of_the_antimeridian_alike() -> None:
    grid = GeoGrid(west=-180.0, north=20.0, pixel_deg=0.1, rows=400, cols=3600)
    radiance = np.zeros((grid.rows, grid.cols))
    radiance[200, 3599] = 100.0  # centred on 179.95°E
    result = propagate(radiance, grid, TABLE)
    west_side = result[200, 3599 - np.arange(1, 20)]
    east_side = result[200, (3599 + np.arange(1, 20)) % 3600]  # 179.95°W onward
    assert np.all(east_side > 0)
    np.testing.assert_allclose(east_side, west_side, rtol=1e-5)


def test_a_regional_grid_does_not_wrap() -> None:
    grid = GeoGrid(west=0.0, north=20.0, pixel_deg=0.1, rows=100, cols=100)
    radiance = np.zeros((grid.rows, grid.cols))
    radiance[50, 99] = 100.0
    assert float(propagate(radiance, grid, TABLE)[50, 0]) == 0.0


def test_equal_light_at_equal_ground_distance_is_equally_bright_at_any_latitude() -> None:
    brightness = []
    for latitude in (0.0, 60.0):
        grid = GeoGrid(west=0.0, north=latitude + 2.0, pixel_deg=PIXEL, rows=120, cols=400)
        row = 60
        area = float(grid.row_area_km2(np.array(float(row))))
        radiance = np.zeros((grid.rows, grid.cols))
        radiance[row, 20] = 1000.0 / area  # the same total upward intensity at both latitudes
        result = propagate(radiance, grid, TABLE)
        cols = np.arange(21, 400, dtype=np.float64)
        lat = grid.row_latitude(np.array(float(row)))
        distance = great_circle_km(lat, lat, (cols - 20) * grid.pixel_deg)
        brightness.append(float(np.interp(100.0, distance, result[row, 21:])))
    assert brightness[1] == pytest.approx(brightness[0], rel=0.02)


def test_band_plan_covers_every_row_once_and_thins_toward_the_pole() -> None:
    grid = GeoGrid(west=-180.0, north=75.0, pixel_deg=1.0 / 120.0, rows=16800, cols=43200)
    bands = list(plan_bands(grid, 0.01))
    assert bands[0].start == 0 and bands[-1].stop == grid.rows
    assert all(a.stop == b.start for a, b in pairwise(bands))
    heights = {b.start: b.stop - b.start for b in bands}
    equator = next(b for b in bands if b.start <= 9000 < b.stop)
    assert heights[0] < equator.stop - equator.start
    for band in bands:
        edge = np.radians(np.max(np.abs(grid.row_latitude(np.array([band.start, band.stop - 1.0])))))
        assert (
            np.tan(edge) * 0.5 * (band.stop - band.start) * np.radians(grid.pixel_deg) <= 0.01
            or band.stop - band.start == 1
        )


def test_results_do_not_depend_on_where_the_bands_fall() -> None:
    grid = GeoGrid(west=0.0, north=62.0, pixel_deg=PIXEL, rows=200, cols=200)
    rng = np.random.default_rng(3)
    radiance = rng.uniform(0.0, 5.0, size=(grid.rows, grid.cols)) * (rng.random((grid.rows, grid.cols)) > 0.9)
    coarse = propagate(radiance, grid, TABLE, max_distance_error=0.01)
    fine = propagate(radiance, grid, TABLE, max_distance_error=0.001)
    np.testing.assert_allclose(coarse, fine, rtol=0.02)


def test_self_pixel_weight_has_converged() -> None:
    grid = GeoGrid(west=0.0, north=1.0, pixel_deg=1.0 / 120.0, rows=240, cols=240)
    kernel = band_kernel(grid, Band(120, 121), TABLE)
    centre = kernel[kernel.shape[0] // 2, kernel.shape[1] // 2]
    n = 256
    offsets = ((np.arange(n) + 0.5) / n - 0.5) * grid.pixel_deg
    lat = float(grid.row_latitude(np.array(120.0)))
    distance = great_circle_km(np.array(lat), lat + offsets.reshape(-1, 1), offsets.reshape(1, -1))
    reference = float(np.mean(TABLE(np.maximum(distance, TABLE.min_km)))) * float(
        grid.row_area_km2(np.array(120.0))
    )
    assert centre == pytest.approx(reference, rel=0.03)
    assert centre == np.max(kernel)


def test_dark_and_empty_inputs() -> None:
    grid = GeoGrid(west=0.0, north=10.0, pixel_deg=0.1, rows=30, cols=30)
    assert not np.any(propagate(np.zeros((30, 30)), grid, TABLE))
    with pytest.raises(ValueError, match="shape"):
        propagate(np.zeros((3, 3)), grid, TABLE)
    bad = np.zeros((30, 30))
    bad[0, 0] = np.nan
    with pytest.raises(ValueError, match="no-data"):
        propagate(bad, grid, TABLE)


def test_polar_rows_are_handled() -> None:
    grid = GeoGrid(west=-180.0, north=90.0, pixel_deg=1.0, rows=20, cols=360)
    radiance = np.zeros((grid.rows, grid.cols))
    radiance[2, 0] = 10.0
    result = propagate(radiance, grid, TABLE)
    assert np.all(np.isfinite(result)) and float(result[2, 180]) >= 0.0
