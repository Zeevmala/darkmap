"""Value tiles: the encoding the browser reads back, and where pixels land."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from pmtiles.reader import MmapSource, Reader

from darkmap.grid import GeoGrid
from darkmap.photometry import mag_from_mcd, mcd_from_mag
from darkmap.tiles import (
    MAG_SCALE,
    NODATA_VALUE,
    block_mean,
    decode_terrarium,
    encode_terrarium,
    sample_bilinear,
    tile_pixel_centres,
    value_tiles,
    write_pmtiles,
)


def decode(png: bytes) -> np.ndarray:
    return decode_terrarium(np.asarray(Image.open(io.BytesIO(png)).convert("RGB"), dtype=np.uint8))


def test_encoding_round_trips_to_a_hundredth_of_a_magnitude() -> None:
    mags = np.linspace(14.0, 22.0, 801)
    decoded = decode_terrarium(encode_terrarium(mags * MAG_SCALE)) / MAG_SCALE
    assert np.max(np.abs(decoded - mags)) < 0.01 / 2
    with pytest.raises(ValueError, match="range"):
        encode_terrarium(np.array([40000.0]))


def test_tile_pixels_cover_the_mercator_square() -> None:
    latitude, longitude = tile_pixel_centres(0, 0, 0)
    assert longitude[0] == pytest.approx(-180.0 + 360.0 / 512)
    assert latitude[0] == pytest.approx(85.0511, abs=0.2) and latitude[-1] == pytest.approx(-latitude[0])
    lat1, lon1 = tile_pixel_centres(3, 7, 3)
    assert lon1[-1] < 180.0 and lat1[-1] > 0.0 > tile_pixel_centres(3, 7, 4)[0][0]


def test_block_mean_ignores_missing_values() -> None:
    values = np.array(
        [
            [1.0, np.nan, 5.0, 5.0],
            [3.0, np.nan, 5.0, 5.0],
            [np.nan, np.nan, 2.0, 4.0],
            [np.nan, np.nan, 6.0, 8.0],
        ]
    )
    np.testing.assert_array_equal(block_mean(values, 2), np.array([[2.0, 5.0], [np.nan, 5.0]]))


def test_sampling_reproduces_a_plane_and_wraps_the_antimeridian() -> None:
    grid = GeoGrid(west=-180.0, north=90.0, pixel_deg=1.0, rows=180, cols=360)
    lat = grid.row_latitude(np.arange(180.0)).reshape(-1, 1)
    plane = np.broadcast_to(2.0 * lat + 300.0, (180, 360)).copy()
    sampled = sample_bilinear(plane, grid, np.array([10.25, -33.7]), np.array([-179.9, 0.3, 179.99]))
    np.testing.assert_allclose(sampled, np.array([[320.5] * 3, [232.6] * 3]))
    step = np.zeros((180, 360))
    step[:, 359] = 1.0  # 179..180°E
    across = sample_bilinear(step, grid, np.array([0.5]), np.array([179.9, -179.9]))
    # Pixel centres sit at 179.5°E and 179.5°W: the two points are 0.4 and 0.6 of the way across.
    assert across[0, 0] == pytest.approx(0.6) and across[0, 1] == pytest.approx(0.4)


def test_sampling_outside_a_regional_grid_is_missing() -> None:
    grid = GeoGrid(west=30.0, north=35.0, pixel_deg=0.5, rows=10, cols=10)
    sampled = sample_bilinear(np.ones((10, 10)), grid, np.array([36.0, 32.0]), np.array([29.0, 32.0, 36.0]))
    np.testing.assert_array_equal(
        np.isfinite(sampled), np.array([[False, False, False], [False, True, False]])
    )


def test_tiles_hold_the_raster_values_at_the_right_place(tmp_path: Path) -> None:
    grid = GeoGrid(west=30.0, north=36.0, pixel_deg=1.0 / 60.0, rows=480, cols=480)  # 30-38°E, 28-36°N
    luminance = np.full((grid.rows, grid.cols), float(mcd_from_mag(np.array(21.5))))
    luminance[120:180, 300:360] = float(mcd_from_mag(np.array(18.0)))  # 33-34°N, 35-36°E
    luminance[400:, :40] = np.nan
    tiles = {(z, x, y): png for z, x, y, png in value_tiles(luminance, grid, max_zoom=7, min_zoom=5)}
    assert {z for z, _, _ in tiles} == {5, 6, 7}

    zoom, lon, lat = 7, 35.5, 33.5
    n = 2**zoom
    fx = (lon + 180.0) / 360.0 * n
    fy = (1.0 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2.0 * n
    tile = decode(tiles[(zoom, int(fx), int(fy))])
    assert tile[int((fy % 1) * 256), int((fx % 1) * 256)] / MAG_SCALE == pytest.approx(18.0, abs=0.01)

    corner = decode(tiles[(7, int((29.0 + 180.0) / 360.0 * n), int(fy))])
    assert corner[0, 0] == NODATA_VALUE  # 28.1°E: west of the raster

    archive = tmp_path / "sky.pmtiles"
    count = write_pmtiles(
        archive, iter((z, x, y, png) for (z, x, y), png in tiles.items()), grid, {"unit": "mag"}
    )
    assert count == len(tiles)
    with archive.open("rb") as handle:
        reader = Reader(MmapSource(handle))
        assert reader.header()["min_zoom"] == 5 and reader.header()["max_zoom"] == 7
        assert reader.get(zoom, int(fx), int(fy)) == tiles[(zoom, int(fx), int(fy))]
        assert reader.metadata()["unit"] == "mag"


def test_low_zoom_averages_luminance_not_magnitudes() -> None:
    grid = GeoGrid(west=-180.0, north=80.0, pixel_deg=0.25, rows=640, cols=1440)
    dark, bright = float(mcd_from_mag(np.array(22.0))), float(mcd_from_mag(np.array(17.0)))
    luminance = np.full((grid.rows, grid.cols), dark)
    luminance[::2, ::2] = bright  # a checkerboard far finer than a zoom-0 pixel
    (_, _, _, png), *_ = value_tiles(luminance, grid, max_zoom=0)
    centre = decode(png)[128, 128] / MAG_SCALE
    expected = float(mag_from_mcd(np.array(0.25 * bright + 0.75 * dark)))
    assert centre == pytest.approx(expected, abs=0.02)


def test_an_empty_raster_writes_nothing(tmp_path: Path) -> None:
    grid = GeoGrid(west=0.0, north=10.0, pixel_deg=1.0, rows=10, cols=10)
    tiles = value_tiles(np.full((10, 10), np.nan), grid, max_zoom=2)
    with pytest.raises(ValueError, match="no tiles"):
        write_pmtiles(tmp_path / "empty.pmtiles", tiles, grid, {})
