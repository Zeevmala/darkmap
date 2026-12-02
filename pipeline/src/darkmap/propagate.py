"""Spreads upward radiance into zenith sky brightness over a whole grid.

The sum over sources is a convolution only where the kernel looks the same from
every observer. On a latitude-longitude grid it does not: a degree of longitude
shrinks toward the poles. So the grid is cut into latitude bands thin enough
that one kernel, built for the band's middle row with exact great-circle
distances and true pixel areas, is right for every row in the band to within a
stated error. Each band is one FFT convolution.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.signal import oaconvolve

from darkmap.atmosphere import EARTH_RADIUS_KM, FloatArray
from darkmap.grid import GeoGrid, great_circle_km
from darkmap.kernel import KernelTable

_NEAR_PIXELS = 3
_NEAR_SUBSAMPLES = 16


@dataclass(frozen=True)
class Band:
    """Rows ``start`` (inclusive) to ``stop`` (exclusive) that share one kernel."""

    start: int
    stop: int

    @property
    def centre_row(self) -> float:
        """Fractional index of the band's middle."""
        return 0.5 * (self.start + self.stop) - 0.5


def plan_bands(grid: GeoGrid, max_distance_error: float, max_rows: int = 240) -> Iterator[Band]:
    """Cut the grid into bands whose east-west distances are right to ``max_distance_error``.

    Moving an observer δ radians of latitude away from the row the kernel was built
    for changes east-west distances by a fraction tan(φ)·δ. The half-height of each
    band is chosen so that stays under the limit at the band's poleward edge.
    """
    if not 0.0 < max_distance_error < 1.0:
        raise ValueError("max_distance_error is a fraction between 0 and 1")
    pixel_rad = math.radians(grid.pixel_deg)
    start = 0
    while start < grid.rows:
        height = 1
        for candidate in range(max_rows, 0, -1):
            stop = min(start + candidate, grid.rows)
            edges = grid.row_latitude(np.array([start, stop - 1], dtype=np.float64))
            poleward = math.radians(min(float(np.max(np.abs(edges))), 89.9))
            if math.tan(poleward) * 0.5 * (stop - start) * pixel_rad <= max_distance_error:
                height = stop - start
                break
        yield Band(start, start + height)
        start += height


def band_kernel(grid: GeoGrid, band: Band, table: KernelTable) -> FloatArray:
    """Weights of every source pixel around an observer in the band's middle row.

    ``kernel[j + half_rows, i + half_cols]`` is the zenith brightness per unit radiance
    from the pixel ``j`` rows south and ``i`` columns east of the observer: the kernel at
    their great-circle distance times that pixel's area. Pixels within a few steps of
    the observer are averaged over sub-pixels, because the kernel grows like 1/distance.
    """
    centre = band.centre_row
    centre_lat = float(grid.row_latitude(np.array(centre)))
    half_rows = math.ceil(table.max_km / (EARTH_RADIUS_KM * math.radians(grid.pixel_deg)))
    # Widest the cut-off circle gets in longitude, from the spherical cap around the observer.
    reach = math.sin(table.max_km / EARTH_RADIUS_KM) / max(math.cos(math.radians(centre_lat)), 1e-9)
    max_cols = grid.cols // 2 - 1 if grid.wraps else grid.cols - 1
    half_cols = (
        max_cols
        if reach >= 1.0
        else min(max_cols, math.ceil(math.degrees(math.asin(reach)) / grid.pixel_deg))
    )

    j = np.arange(-half_rows, half_rows + 1, dtype=np.float64).reshape(-1, 1)
    i = np.arange(-half_cols, half_cols + 1, dtype=np.float64).reshape(1, -1)
    source_lat = grid.row_latitude(centre + j)
    area = grid.row_area_km2(centre + j)
    on_globe = np.abs(source_lat) <= 90.0
    distance = great_circle_km(np.array(centre_lat), np.clip(source_lat, -90.0, 90.0), i * grid.pixel_deg)
    kernel = np.where(on_globe & (distance > 0.0), table(np.maximum(distance, table.min_km)) * area, 0.0)

    n = _NEAR_SUBSAMPLES
    offsets = (np.arange(n, dtype=np.float64) + 0.5) / n - 0.5
    for dj in range(-_NEAR_PIXELS, _NEAR_PIXELS + 1):
        for di in range(-min(_NEAR_PIXELS, half_cols), min(_NEAR_PIXELS, half_cols) + 1):
            sub_lat = grid.row_latitude(centre + dj + offsets.reshape(-1, 1))
            sub_distance = great_circle_km(
                np.array(centre_lat), sub_lat, (di + offsets.reshape(1, -1)) * grid.pixel_deg
            )
            mean = float(np.mean(table(np.maximum(sub_distance, table.min_km))))
            kernel[dj + half_rows, di + half_cols] = mean * float(grid.row_area_km2(np.array(centre + dj)))
    return kernel


def propagate(
    radiance: NDArray[np.floating],
    grid: GeoGrid,
    table: KernelTable,
    max_distance_error: float = 0.01,
) -> NDArray[np.float32]:
    """Artificial zenith sky brightness for every pixel, in the unit of ``radiance``.

    Args:
        radiance: Upward radiance, shape ``(grid.rows, grid.cols)``, EPSG:4326, finite and
            non-negative. Replace no-data with 0 before calling: an unlit pixel emits nothing.
        grid: Geometry of ``radiance``. A grid spanning 360° wraps across the antimeridian;
            any other grid treats everything outside it as dark.
        table: The kernel and its cut-off distance.
        max_distance_error: Largest fractional error in east-west distance allowed inside a band.

    Returns:
        Brightness with the shape of ``radiance``.
    """
    if radiance.shape != (grid.rows, grid.cols):
        raise ValueError(f"radiance has shape {radiance.shape}, grid is {(grid.rows, grid.cols)}")
    if not np.all(np.isfinite(radiance)) or np.any(radiance < 0):
        raise ValueError("radiance must be finite and non-negative; fill no-data with 0 first")

    out = np.zeros((grid.rows, grid.cols), dtype=np.float32)
    for band in plan_bands(grid, max_distance_error):
        kernel = band_kernel(grid, band, table)
        half_rows, half_cols = kernel.shape[0] // 2, kernel.shape[1] // 2
        rows = np.arange(band.start - half_rows, band.stop + half_rows)
        inside = (rows >= 0) & (rows < grid.rows)
        if not np.any(radiance[rows[inside]]):
            continue
        cols = np.arange(-half_cols, grid.cols + half_cols)
        window = np.zeros((rows.size, cols.size), dtype=np.float64)
        if grid.wraps:
            window[inside] = radiance[np.ix_(rows[inside], cols % grid.cols)]
        else:
            window[np.ix_(inside, (cols >= 0) & (cols < grid.cols))] = radiance[rows[inside]]
        # oaconvolve flips the kernel; flipping it first makes this the sum over offsets.
        out[band.start : band.stop] = np.maximum(oaconvolve(window, kernel[::-1, ::-1], mode="valid"), 0.0)
    return out
