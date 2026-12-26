"""The VNP46A4 tile reader, against a SYNTHETIC file with the product's layout.

No real tile is read here. The expected values are the numbers the test wrote
and the tile corners in plain degrees, not anything the reader computed.
"""

from __future__ import annotations

from pathlib import Path

import h5py
import numpy as np
import pytest
from synthetic_vnp46a4 import SYNTHETIC_NOTE, synthetic_tile_name, write_synthetic_vnp46a4

from darkmap.source import (
    DEFAULT_LAYER,
    LAND_WATER_LAND_CODES,
    LAYERS,
    PIXEL_ARCSEC,
    QUALITY_FILL_VALUE,
    QUALITY_GAP_FILLED,
    QUALITY_GOOD,
    QUALITY_POOR,
    TILE_PIXELS,
    NotVnp46a4Error,
    read_vnp46a4_tile,
    tile_grid,
)

PIXELS = 24
NAN = float("nan")


def ramp() -> np.ndarray:
    """Made-up radiance that float32 stores exactly, different in every pixel."""
    return (np.arange(PIXELS * PIXELS, dtype=np.float64).reshape(PIXELS, PIXELS) + 1.0) * 0.125


def good() -> np.ndarray:
    return np.full((PIXELS, PIXELS), QUALITY_GOOD, dtype=np.uint8)


def test_the_fixture_cannot_be_mistaken_for_real_data(tmp_path: Path) -> None:
    path = write_synthetic_vnp46a4(tmp_path, ramp(), good())
    assert "SYNTHETIC" in path.name
    with h5py.File(path, "r") as file:
        assert file.attrs["SyntheticFixture"] == SYNTHETIC_NOTE
    assert path.stat().st_size < 100_000


def test_good_pixels_come_back_as_written_and_fill_becomes_nan(tmp_path: Path) -> None:
    radiance = ramp()
    radiance[0, 0] = NAN
    radiance[7, 13] = NAN
    tile = read_vnp46a4_tile(write_synthetic_vnp46a4(tmp_path, radiance, good()), tile_pixels=PIXELS)
    assert tile.radiance.dtype == np.float64
    assert tile.layer == DEFAULT_LAYER == "AllAngle_Composite_Snow_Free"
    assert np.isnan(tile.radiance[0, 0]) and np.isnan(tile.radiance[7, 13])
    assert int(np.isnan(tile.radiance).sum()) == 2
    np.testing.assert_array_equal(tile.radiance[1:6], ramp()[1:6])
    np.testing.assert_array_equal(tile.valid, np.isfinite(radiance))


def test_the_default_fill_applies_when_a_float_layer_has_no_fill_attribute(tmp_path: Path) -> None:
    radiance = ramp()
    radiance[3, 4] = NAN
    path = write_synthetic_vnp46a4(tmp_path, radiance, good(), write_fill_attribute=False)
    tile = read_vnp46a4_tile(path, tile_pixels=PIXELS)
    assert np.isnan(tile.radiance[3, 4]) and int(np.isnan(tile.radiance).sum()) == 1


def test_fill_scale_and_offset_are_read_from_the_attributes(tmp_path: Path) -> None:
    # Stored as integers with fill −1, scale 0.1 and offset 2.0: none of them the reader's defaults.
    radiance = np.full((PIXELS, PIXELS), 2.0 + 0.1 * 57)
    radiance[0, :] = 2.0 + 0.1 * np.arange(PIXELS)
    radiance[5, 5] = NAN
    path = write_synthetic_vnp46a4(tmp_path, radiance, good(), integer_scaling=(-1, 0.1, 2.0))
    with h5py.File(path, "r") as file:
        raw = file["HDFEOS/GRIDS/VIIRS_Grid_DNB_2d/Data Fields/AllAngle_Composite_Snow_Free"]
        assert raw.dtype == np.int16 and raw[5, 5] == -1 and raw[0, 3] == 3 and raw[9, 9] == 57
    tile = read_vnp46a4_tile(path, tile_pixels=PIXELS)
    assert np.isnan(tile.radiance[5, 5]) and int(np.isnan(tile.radiance).sum()) == 1
    assert tile.radiance[0, 3] == pytest.approx(2.3, abs=1e-12)
    assert tile.radiance[9, 9] == pytest.approx(7.7, abs=1e-12)
    # Raw 0 is a real value here (2.0), not a hole.
    assert tile.radiance[0, 0] == pytest.approx(2.0, abs=1e-12)


def test_an_integer_layer_without_a_fill_attribute_is_refused(tmp_path: Path) -> None:
    path = write_synthetic_vnp46a4(
        tmp_path, ramp(), good(), integer_scaling=(-1, 0.1, 0.0), write_fill_attribute=False
    )
    with pytest.raises(NotVnp46a4Error, match="_FillValue"):
        read_vnp46a4_tile(path, tile_pixels=PIXELS)


def quality_columns() -> np.ndarray:
    """Column 0 good, 1 poor, 2 gap-filled, 3 fill, the rest good."""
    quality = good()
    quality[:, 1] = QUALITY_POOR
    quality[:, 2] = QUALITY_GAP_FILLED
    quality[:, 3] = QUALITY_FILL_VALUE
    return quality


@pytest.mark.parametrize(
    ("accepted", "kept_columns"),
    [
        ((QUALITY_GOOD,), [True, False, False]),
        ((QUALITY_GOOD, QUALITY_POOR), [True, True, False]),
        ((QUALITY_GOOD, QUALITY_GAP_FILLED), [True, False, True]),
        ((QUALITY_GOOD, QUALITY_POOR, QUALITY_GAP_FILLED), [True, True, True]),
        ((QUALITY_GAP_FILLED,), [False, False, True]),
    ],
)
def test_each_quality_policy_keeps_only_its_codes(
    tmp_path: Path, accepted: tuple[int, ...], kept_columns: list[bool]
) -> None:
    path = write_synthetic_vnp46a4(tmp_path, ramp(), quality_columns())
    tile = read_vnp46a4_tile(path, accept_quality=accepted, tile_pixels=PIXELS)
    for column, kept in enumerate(kept_columns):
        assert bool(np.all(np.isfinite(tile.radiance[:, column]))) is kept
        assert bool(np.all(np.isnan(tile.radiance[:, column]))) is not kept
    assert np.all(np.isnan(tile.radiance[:, 3])), "quality fill is never accepted"
    assert bool(np.all(np.isfinite(tile.radiance[:, 4:]))) is (QUALITY_GOOD in accepted)
    assert bool(np.all(np.isnan(tile.radiance[:, 4:]))) is (QUALITY_GOOD not in accepted)


def test_the_default_policy_is_good_quality_only(tmp_path: Path) -> None:
    assert (QUALITY_GOOD, QUALITY_POOR, QUALITY_GAP_FILLED, QUALITY_FILL_VALUE) == (0, 1, 2, 255)
    tile = read_vnp46a4_tile(write_synthetic_vnp46a4(tmp_path, ramp(), quality_columns()), tile_pixels=PIXELS)
    np.testing.assert_array_equal(tile.valid, quality_columns() == 0)


@pytest.mark.parametrize("accepted", [(), (7,), (QUALITY_GOOD, QUALITY_FILL_VALUE)])
def test_a_quality_policy_must_name_known_codes(tmp_path: Path, accepted: tuple[int, ...]) -> None:
    path = write_synthetic_vnp46a4(tmp_path, ramp(), good())
    with pytest.raises(ValueError, match="quality"):
        read_vnp46a4_tile(path, accept_quality=accepted, tile_pixels=PIXELS)


def test_the_land_water_mask_is_applied_only_on_request(tmp_path: Path) -> None:
    land_water = np.ones((PIXELS, PIXELS), dtype=np.uint8)  # land
    land_water[:, 0] = 3  # sea
    land_water[:, 1] = 2  # inland water
    land_water[:, 2] = 0  # desert
    land_water[:, 3] = 255  # fill
    path = write_synthetic_vnp46a4(tmp_path, ramp(), good(), land_water=land_water)
    assert np.all(np.isfinite(read_vnp46a4_tile(path, tile_pixels=PIXELS).radiance))
    assert LAND_WATER_LAND_CODES == (0, 1)
    tile = read_vnp46a4_tile(path, accept_land_water=LAND_WATER_LAND_CODES, tile_pixels=PIXELS)
    np.testing.assert_array_equal(tile.valid, land_water <= 1)

    without = write_synthetic_vnp46a4(tmp_path, ramp(), good(), h=21)
    with pytest.raises(NotVnp46a4Error, match="Land_Water_Mask"):
        read_vnp46a4_tile(without, accept_land_water=LAND_WATER_LAND_CODES, tile_pixels=PIXELS)


def test_a_real_tile_is_2400_pixels_of_15_arc_seconds() -> None:
    assert TILE_PIXELS == 2400
    assert PIXEL_ARCSEC == 15.0
    grid = tile_grid(20, 5)
    assert (grid.rows, grid.cols) == (2400, 2400)
    assert grid.pixel_deg * 3600.0 == pytest.approx(15.0, rel=1e-12)


def test_h20v05_covers_20_to_30_east_and_30_to_40_north(tmp_path: Path) -> None:
    tile = read_vnp46a4_tile(write_synthetic_vnp46a4(tmp_path, ramp(), good(), h=20, v=5), tile_pixels=PIXELS)
    grid = tile.grid
    assert (tile.h, tile.v) == (20, 5)
    assert (grid.west, grid.north) == (20.0, 40.0)
    assert grid.south == pytest.approx(30.0, abs=1e-9)
    assert grid.west + grid.cols * grid.pixel_deg == pytest.approx(30.0, abs=1e-9)
    assert (grid.rows, grid.cols) == (PIXELS, PIXELS)
    # Pixel centres, rows north to south: the first row sits half a pixel below 40°N.
    assert float(grid.row_latitude(np.array(0.0))) == pytest.approx(40.0 - 5.0 / PIXELS)


@pytest.mark.parametrize(
    ("h", "v", "west", "north"),
    [(0, 0, -180.0, 90.0), (35, 17, 170.0, -80.0), (18, 9, 0.0, 0.0), (17, 8, -10.0, 10.0)],
)
def test_tile_indices_count_east_from_180_west_and_south_from_the_north_pole(
    h: int, v: int, west: float, north: float
) -> None:
    grid = tile_grid(h, v)
    assert (grid.west, grid.north) == (west, north)
    assert grid.south == pytest.approx(north - 10.0, abs=1e-9)


@pytest.mark.parametrize(("h", "v"), [(36, 0), (0, 18), (-1, 3)])
def test_tile_indices_off_the_globe_are_rejected(h: int, v: int) -> None:
    with pytest.raises(ValueError, match="tile"):
        tile_grid(h, v)


def test_a_file_of_the_wrong_size_is_refused(tmp_path: Path) -> None:
    path = write_synthetic_vnp46a4(tmp_path, ramp(), good())
    with pytest.raises(NotVnp46a4Error, match="2400"):
        read_vnp46a4_tile(path)


@pytest.mark.parametrize("described", [(21, 5), (20, 6)])
def test_coordinates_that_disagree_with_the_file_name_are_refused(
    tmp_path: Path, described: tuple[int, int]
) -> None:
    path = write_synthetic_vnp46a4(tmp_path, ramp(), good(), h=20, v=5, metadata_tile=described)
    with pytest.raises(NotVnp46a4Error, match="h20v05"):
        read_vnp46a4_tile(path, tile_pixels=PIXELS)


def test_the_monthly_product_is_refused_by_name(tmp_path: Path) -> None:
    path = write_synthetic_vnp46a4(tmp_path, ramp(), good(), product="VNP46A3")
    with pytest.raises(NotVnp46a4Error, match="VNP46A4"):
        read_vnp46a4_tile(path, tile_pixels=PIXELS)


def test_a_daily_product_renamed_as_vnp46a4_is_refused_by_layout(tmp_path: Path) -> None:
    path = write_synthetic_vnp46a4(tmp_path, ramp(), good(), grid_group_path="HDFEOS/GRIDS/VNP_Grid_DNB")
    with pytest.raises(NotVnp46a4Error, match="VIIRS_Grid_DNB_2d"):
        read_vnp46a4_tile(path, tile_pixels=PIXELS)


def test_a_short_name_attribute_of_another_product_is_refused(tmp_path: Path) -> None:
    path = write_synthetic_vnp46a4(tmp_path, ramp(), good(), short_name="VNP46A3")
    with pytest.raises(NotVnp46a4Error, match="ShortName"):
        read_vnp46a4_tile(path, tile_pixels=PIXELS)
    fine = write_synthetic_vnp46a4(tmp_path, ramp(), good(), h=21, short_name="VNP46A4")
    assert read_vnp46a4_tile(fine, tile_pixels=PIXELS).h == 21


def test_a_file_that_is_not_hdf5_is_refused(tmp_path: Path) -> None:
    path = tmp_path / synthetic_tile_name(20, 5)
    path.write_bytes(b"<html>Earthdata Login</html>")
    with pytest.raises(NotVnp46a4Error, match="HDF5"):
        read_vnp46a4_tile(path)


def test_the_underscore_spelling_of_the_data_fields_group_is_read(tmp_path: Path) -> None:
    path = write_synthetic_vnp46a4(tmp_path, ramp(), good(), data_fields_name="Data_Fields")
    np.testing.assert_array_equal(read_vnp46a4_tile(path, tile_pixels=PIXELS).radiance, ramp())


def test_an_unknown_layer_name_is_refused_before_the_file_is_opened(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="DNB_At_Sensor_Radiance"):
        read_vnp46a4_tile(tmp_path / synthetic_tile_name(20, 5), layer="DNB_At_Sensor_Radiance")
    assert "NearNadir_Composite_Snow_Free" in LAYERS and len(LAYERS) == 6


def test_a_layer_or_quality_layer_missing_from_the_file_is_refused(tmp_path: Path) -> None:
    path = write_synthetic_vnp46a4(tmp_path, ramp(), good())
    with pytest.raises(NotVnp46a4Error, match="NearNadir_Composite_Snow_Free"):
        read_vnp46a4_tile(path, layer="NearNadir_Composite_Snow_Free", tile_pixels=PIXELS)
    with h5py.File(path, "a") as file:
        del file["HDFEOS/GRIDS/VIIRS_Grid_DNB_2d/Data Fields/AllAngle_Composite_Snow_Free_Quality"]
    with pytest.raises(NotVnp46a4Error, match="AllAngle_Composite_Snow_Free_Quality"):
        read_vnp46a4_tile(path, tile_pixels=PIXELS)
