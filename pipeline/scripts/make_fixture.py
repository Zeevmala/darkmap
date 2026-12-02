"""Builds a small SYNTHETIC sky-brightness archive for developing and testing the web map.

Nothing here is measured. Towns are Gaussian blobs of made-up radiance sized by
rough population, pushed through the real propagation and tiling code with an
arbitrary brightness scale. The archive's metadata says so, and the web app
shows that on screen. It must never be deployed.

    uv run python scripts/make_fixture.py ../web/public/fixture/sky.pmtiles
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from darkmap.atmosphere import FloatArray
from darkmap.grid import GeoGrid, great_circle_km
from darkmap.kernel import KernelTable
from darkmap.photometry import NATURAL_SKY_MCD_M2
from darkmap.propagate import propagate
from darkmap.tiles import value_tiles, write_pmtiles

# (latitude, longitude, population in millions) — approximate, for shape only.
TOWNS = [
    (30.04, 31.24, 20.0), (31.20, 29.92, 5.0), (32.08, 34.78, 4.0), (31.78, 35.22, 1.2),
    (32.80, 35.00, 1.0), (31.25, 34.79, 0.4), (29.56, 34.95, 0.1), (31.95, 35.93, 4.0),
    (33.51, 36.29, 2.5), (33.89, 35.50, 2.2), (34.73, 36.72, 0.8), (36.20, 37.16, 2.0),
    (35.17, 33.36, 0.3), (34.68, 33.04, 0.2), (36.90, 30.70, 1.3), (37.00, 35.32, 1.8),
    (30.60, 32.27, 0.7), (31.26, 32.30, 0.7), (27.18, 31.18, 0.5), (25.69, 32.64, 0.5),
    (29.53, 35.01, 0.2), (30.59, 31.50, 1.5), (31.04, 31.38, 1.0), (29.97, 32.55, 0.7),
    (30.61, 34.80, 0.005),
]  # fmt: skip
GRID = GeoGrid(west=24.0, north=38.0, pixel_deg=1.0 / 120.0, rows=1560, cols=1920)  # 24-40°E, 25-38°N
SYNTHETIC_SCALE_MCD_PER_RADIANCE = 0.6
MAX_ZOOM = 8


def synthetic_radiance() -> FloatArray:
    """Made-up upward radiance on ``GRID`` (EPSG:4326), one blob per town."""
    radiance = np.zeros((GRID.rows, GRID.cols))
    latitude = GRID.row_latitude(np.arange(GRID.rows, dtype=np.float64)).reshape(-1, 1)
    longitude = (GRID.west + (np.arange(GRID.cols, dtype=np.float64) + 0.5) * GRID.pixel_deg).reshape(1, -1)
    for town_lat, town_lon, millions in TOWNS:
        sigma_km = 2.0 + 4.0 * np.sqrt(millions)
        near_rows = np.abs(latitude[:, 0] - town_lat) < 1.0
        near_cols = np.abs(longitude[0] - town_lon) < 1.2
        distance = great_circle_km(
            np.array(town_lat), latitude[near_rows], longitude[:, near_cols] - town_lon
        )
        radiance[np.ix_(near_rows, near_cols)] += (
            60.0 * millions**0.3 * np.exp(-0.5 * (distance / sigma_km) ** 2)
        )
    return radiance


def main(target: Path) -> None:
    """Write the synthetic archive to ``target``."""
    artificial = propagate(synthetic_radiance(), GRID, KernelTable()) * SYNTHETIC_SCALE_MCD_PER_RADIANCE
    luminance = artificial.astype(np.float64) + NATURAL_SKY_MCD_M2
    target.parent.mkdir(parents=True, exist_ok=True)
    count = write_pmtiles(
        target,
        value_tiles(luminance, GRID, max_zoom=MAX_ZOOM),
        GRID,
        {
            "name": "darkmap sky brightness (SYNTHETIC)",
            "synthetic": True,
            "description": "Made-up lights through the real model. Not a measurement.",
            "encoding": "terrarium",
            "unit": "mag/arcsec2 x 100",
            "nodata": 0,
        },
    )
    print(f"wrote {count} tiles to {target} ({target.stat().st_size / 1e6:.1f} MB)")
    print(
        f"brightest {-2.5 * np.log10(luminance.max() * 1e-3 / 10.8e4):.2f}, darkest "
        f"{-2.5 * np.log10(luminance.min() * 1e-3 / 10.8e4):.2f} mag/arcsec2"
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
