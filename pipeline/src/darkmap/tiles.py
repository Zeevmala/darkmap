"""Value tiles: sky brightness as numbers the browser can colour and read back.

A tile is a 256-pixel Web Mercator (EPSG:3857) PNG in Terrarium encoding, the
format MapLibre reads as ``raster-dem``. The encoded "elevation" is brightness
in hundredths of a magnitude: 21.75 mag/arcsec² is stored as 2175. Pixels with
no data store 0, which no real sky reaches.

The source raster is EPSG:4326. Each zoom level is sampled from a copy of the
source averaged down, in luminance, to about the tile's pixel size, so a small
bright town still shows at low zoom instead of falling between samples.
"""

from __future__ import annotations

import io
import math
from collections.abc import Iterator
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

from darkmap.atmosphere import FloatArray
from darkmap.grid import GeoGrid
from darkmap.photometry import mag_from_mcd

TILE_SIZE = 256
MAG_SCALE = 100.0
NODATA_VALUE = 0.0
_TERRARIUM_OFFSET = 32768.0
MAX_MERCATOR_LATITUDE = math.degrees(math.atan(math.sinh(math.pi)))


def encode_terrarium(value: FloatArray) -> NDArray[np.uint8]:
    """RGB bytes, shape ``(..., 3)``, for values in the Terrarium range, to 1/256 of a unit."""
    shifted = np.asarray(value, dtype=np.float64) + _TERRARIUM_OFFSET
    if np.any(shifted < 0) or np.any(shifted >= 65536):
        raise ValueError("value outside the Terrarium range -32768..32768")
    fixed = np.round(shifted * 256.0).astype(np.int64)
    fixed = np.minimum(fixed, 65536 * 256 - 1)
    return np.stack([fixed >> 16, (fixed >> 8) & 0xFF, fixed & 0xFF], axis=-1).astype(np.uint8)


def decode_terrarium(rgb: NDArray[np.uint8]) -> FloatArray:
    """Inverse of ``encode_terrarium``; the formula the browser uses."""
    channels = rgb.astype(np.float64)
    result: FloatArray = (
        channels[..., 0] * 256.0 + channels[..., 1] + channels[..., 2] / 256.0 - _TERRARIUM_OFFSET
    )
    return result


def tile_pixel_centres(zoom: int, x: int, y: int) -> tuple[FloatArray, FloatArray]:
    """Latitude (per row) and longitude (per column) in degrees of a tile's pixel centres."""
    span = TILE_SIZE * 2**zoom
    cols = x * TILE_SIZE + np.arange(TILE_SIZE, dtype=np.float64) + 0.5
    rows = y * TILE_SIZE + np.arange(TILE_SIZE, dtype=np.float64) + 0.5
    longitude = cols / span * 360.0 - 180.0
    latitude = np.degrees(np.arctan(np.sinh(np.pi * (1.0 - 2.0 * rows / span))))
    return latitude, longitude


def block_mean(values: FloatArray, factor: int) -> FloatArray:
    """Mean over ``factor`` × ``factor`` blocks, ignoring NaN; a block of only NaN stays NaN."""
    if factor == 1:
        return values
    rows, cols = values.shape[0] // factor, values.shape[1] // factor
    if rows == 0 or cols == 0:
        raise ValueError("raster is smaller than one block")
    blocks = values[: rows * factor, : cols * factor].reshape(rows, factor, cols, factor)
    valid = np.isfinite(blocks)
    count = valid.sum(axis=(1, 3))
    total = np.where(valid, blocks, 0.0).sum(axis=(1, 3))
    result: FloatArray = np.where(count > 0, total / np.maximum(count, 1), np.nan)
    return result


def sample_bilinear(
    values: FloatArray, grid: GeoGrid, latitude: FloatArray, longitude: FloatArray
) -> FloatArray:
    """Values at points given as a latitude column and a longitude row, NaN outside the grid.

    Longitudes wrap on a grid that spans the globe. A point whose four neighbours include
    NaN takes the weighted mean of the finite ones.
    """
    row = (grid.north - latitude.reshape(-1, 1)) / grid.pixel_deg - 0.5
    col = (longitude.reshape(1, -1) - grid.west) / grid.pixel_deg - 0.5
    if grid.wraps:
        col = np.mod(col, grid.cols)
    row0 = np.floor(row).astype(np.int64)
    col0 = np.floor(col).astype(np.int64)
    weight_row = row - row0
    weight_col = col - col0
    inside = (
        (row >= -0.5) & (row <= grid.rows - 0.5) & (grid.wraps | ((col >= -0.5) & (col <= grid.cols - 0.5)))
    )

    total = np.zeros(np.broadcast_shapes(row.shape, col.shape))
    weight = np.zeros_like(total)
    for d_row, w_row in ((0, 1.0 - weight_row), (1, weight_row)):
        for d_col, w_col in ((0, 1.0 - weight_col), (1, weight_col)):
            r = np.clip(row0 + d_row, 0, grid.rows - 1)
            c = np.mod(col0 + d_col, grid.cols) if grid.wraps else np.clip(col0 + d_col, 0, grid.cols - 1)
            sample = values[r, c]
            w = np.where(np.isfinite(sample), w_row * w_col, 0.0)
            total += np.where(np.isfinite(sample), sample, 0.0) * w
            weight += w
    result: FloatArray = np.where(inside & (weight > 0), total / np.maximum(weight, 1e-300), np.nan)
    return result


def value_tiles(
    luminance_mcd_m2: FloatArray, grid: GeoGrid, max_zoom: int, min_zoom: int = 0
) -> Iterator[tuple[int, int, int, bytes]]:
    """Encoded PNG tiles of total zenith luminance, as ``(zoom, x, y, png)``; empty tiles are skipped.

    Args:
        luminance_mcd_m2: Total sky luminance (natural plus artificial), EPSG:4326, NaN where unknown.
        grid: Geometry of the raster.
        max_zoom: Deepest zoom to write.
        min_zoom: Shallowest zoom to write.
    """
    if luminance_mcd_m2.shape != (grid.rows, grid.cols):
        raise ValueError(f"raster has shape {luminance_mcd_m2.shape}, grid is {(grid.rows, grid.cols)}")
    east = grid.west + grid.cols * grid.pixel_deg
    for zoom in range(min_zoom, max_zoom + 1):
        tile_pixel_deg = 360.0 / (TILE_SIZE * 2**zoom)
        factor = max(1, 2 ** math.floor(math.log2(max(tile_pixel_deg / grid.pixel_deg, 1.0))))
        factor = min(factor, grid.rows, grid.cols)
        level = block_mean(luminance_mcd_m2, factor)
        level_grid = GeoGrid(grid.west, grid.north, grid.pixel_deg * factor, level.shape[0], level.shape[1])
        n = 2**zoom
        x_first = 0 if grid.wraps else max(0, math.floor((grid.west + 180.0) / 360.0 * n))
        x_last = n - 1 if grid.wraps else min(n - 1, math.floor((east + 180.0) / 360.0 * n - 1e-12))
        y_first = _tile_row(min(grid.north, MAX_MERCATOR_LATITUDE), n)
        y_last = _tile_row(max(grid.south, -MAX_MERCATOR_LATITUDE), n)
        for y in range(y_first, y_last + 1):
            for x in range(x_first, x_last + 1):
                latitude, longitude = tile_pixel_centres(zoom, x, y)
                sampled = sample_bilinear(level, level_grid, latitude, longitude)
                known = np.isfinite(sampled)
                if not np.any(known):
                    continue
                encoded = np.where(
                    known, mag_from_mcd(np.where(known, sampled, 1.0)) * MAG_SCALE, NODATA_VALUE
                )
                buffer = io.BytesIO()
                Image.fromarray(encode_terrarium(encoded), mode="RGB").save(
                    buffer, format="PNG", optimize=True
                )
                yield zoom, x, y, buffer.getvalue()


def _tile_row(latitude: float, n: int) -> int:
    """Row of the tile containing a latitude at a zoom with ``n`` tiles per side."""
    fraction = (1.0 - math.asinh(math.tan(math.radians(latitude))) / math.pi) / 2.0
    return min(n - 1, max(0, math.floor(fraction * n - 1e-12)))


def write_pmtiles(
    path: Path,
    tiles: Iterator[tuple[int, int, int, bytes]],
    grid: GeoGrid,
    metadata: dict[str, object],
) -> int:
    """Write tiles to a PMTiles archive and return how many were written."""
    entries = sorted(((zxy_to_tileid(z, x, y), z, png) for z, x, y, png in tiles), key=lambda e: e[0])
    if not entries:
        raise ValueError("no tiles to write: the raster holds no data")
    zooms = [z for _, z, _ in entries]
    east = grid.west + grid.cols * grid.pixel_deg
    with path.open("wb") as handle:
        writer = Writer(handle)
        for tile_id, _, png in entries:
            writer.write_tile(tile_id, png)
        writer.finalize(
            {
                "tile_type": TileType.PNG,
                "tile_compression": Compression.NONE,
                "min_zoom": min(zooms),
                "max_zoom": max(zooms),
                "min_lon_e7": round(grid.west * 1e7),
                "min_lat_e7": round(max(grid.south, -MAX_MERCATOR_LATITUDE) * 1e7),
                "max_lon_e7": round(east * 1e7),
                "max_lat_e7": round(min(grid.north, MAX_MERCATOR_LATITUDE) * 1e7),
                "center_zoom": min(zooms),
                "center_lon_e7": round((grid.west + east) / 2 * 1e7),
                "center_lat_e7": round((grid.north + grid.south) / 2 * 1e7),
            },
            metadata,
        )
    return len(entries)
