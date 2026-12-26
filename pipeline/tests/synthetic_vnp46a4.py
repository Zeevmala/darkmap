"""Writes a tiny SYNTHETIC file laid out like a NASA Black Marble VNP46A4 tile, for tests only.

Nothing here is measured and nothing is downloaded. The file copies the group,
dataset and attribute layout that ``darkmap.source`` reads, with a few dozen
pixels instead of 2400 × 2400 and made-up numbers. It says so three times: the
word SYNTHETIC in the file name, a root attribute, and the production-time
field of the name, which a real tile fills with digits. It is written to a
temporary directory by the tests and never enters git.
"""

from __future__ import annotations

from pathlib import Path

import h5py
import numpy as np
from numpy.typing import NDArray

from darkmap.source import (
    DATA_FIELDS_GROUP_NAMES,
    DEFAULT_LAYER,
    GRID_GROUP_PATH,
    LAND_WATER_FILL_VALUE,
    LAND_WATER_LAYER,
    QUALITY_FILL_VALUE,
    QUALITY_SUFFIX,
    RADIANCE_FILL_VALUE,
    STRUCT_METADATA_PATH,
    TILE_SIZE_DEG,
)

SYNTHETIC_NOTE = "SYNTHETIC test fixture written by darkmap's tests. Not NASA data. Not measured."


def synthetic_tile_name(h: int, v: int, product: str = "VNP46A4") -> str:
    """A file name in the product's pattern whose production-time field reads SYNTHETIC."""
    return f"{product}.A2023001.h{h:02d}v{v:02d}.002.SYNTHETIC.h5"


def _packed_dms(degrees: float) -> str:
    """Whole degrees in HDF-EOS packed DDDMMMSSS.SS form, as StructMetadata writes corners."""
    return f"{degrees * 1e6:.6f}"


def write_synthetic_vnp46a4(
    directory: Path,
    radiance: NDArray[np.floating],
    quality: NDArray[np.integer],
    *,
    h: int = 20,
    v: int = 5,
    layer: str = DEFAULT_LAYER,
    land_water: NDArray[np.integer] | None = None,
    integer_scaling: tuple[int, float, float] | None = None,
    product: str = "VNP46A4",
    grid_group_path: str = GRID_GROUP_PATH,
    data_fields_name: str = DATA_FIELDS_GROUP_NAMES[0],
    short_name: str | None = None,
    metadata_tile: tuple[int, int] | None = None,
    write_fill_attribute: bool = True,
) -> Path:
    """Write one synthetic tile and return its path.

    Args:
        directory: Where to write; the tests pass ``tmp_path``.
        radiance: Square array of made-up radiance in nW·cm⁻²·sr⁻¹; NaN marks a fill pixel.
        quality: Quality codes of the same shape, written as unsigned bytes.
        h, v: Tile indices written into the file name.
        layer: Name of the composite dataset.
        land_water: Optional land/water codes of the same shape.
        integer_scaling: ``(fill, scale, offset)`` to store the radiance as 16-bit integers with
            ``scale_factor`` and ``add_offset`` attributes instead of 32-bit floats.
        product: Product short name in the file name.
        grid_group_path: HDF-EOS grid group; change it to imitate another product.
        data_fields_name: Name of the data-fields group.
        short_name: Value of a root ``ShortName`` attribute, when given.
        metadata_tile: Tile the coordinates and StructMetadata describe; defaults to ``(h, v)``.
        write_fill_attribute: Write ``_FillValue`` on the radiance dataset.
    """
    pixels = radiance.shape[0]
    meta_h, meta_v = metadata_tile if metadata_tile is not None else (h, v)
    west = -180.0 + TILE_SIZE_DEG * meta_h
    north = 90.0 - TILE_SIZE_DEG * meta_v
    pixel_deg = TILE_SIZE_DEG / pixels

    path = directory / synthetic_tile_name(h, v, product)
    with h5py.File(path, "w") as file:
        file.attrs["SyntheticFixture"] = SYNTHETIC_NOTE
        if short_name is not None:
            file.attrs["ShortName"] = short_name
        fields = file.create_group(f"{grid_group_path}/{data_fields_name}")

        if integer_scaling is None:
            stored: NDArray[np.generic] = np.where(np.isnan(radiance), RADIANCE_FILL_VALUE, radiance).astype(
                np.float32
            )
            dataset = fields.create_dataset(layer, data=stored)
            if write_fill_attribute:
                dataset.attrs["_FillValue"] = np.float32(RADIANCE_FILL_VALUE)
        else:
            fill, scale, offset = integer_scaling
            stored = np.where(np.isnan(radiance), fill, np.round((radiance - offset) / scale)).astype(
                np.int16
            )
            dataset = fields.create_dataset(layer, data=stored)
            if write_fill_attribute:
                dataset.attrs["_FillValue"] = np.int16(fill)
            dataset.attrs["scale_factor"] = np.float64(scale)
            dataset.attrs["add_offset"] = np.float64(offset)
        dataset.attrs["units"] = "nWatts/(cm^2 sr)"

        quality_dataset = fields.create_dataset(layer + QUALITY_SUFFIX, data=quality.astype(np.uint8))
        quality_dataset.attrs["_FillValue"] = np.uint8(QUALITY_FILL_VALUE)

        if land_water is not None:
            mask_dataset = fields.create_dataset(LAND_WATER_LAYER, data=land_water.astype(np.uint8))
            mask_dataset.attrs["_FillValue"] = np.uint8(LAND_WATER_FILL_VALUE)

        fields.create_dataset("lat", data=north - (np.arange(pixels) + 0.5) * pixel_deg)
        fields.create_dataset("lon", data=west + (np.arange(pixels) + 0.5) * pixel_deg)

        struct = (
            "GROUP=GridStructure\n\tGROUP=GRID_1\n"
            f'\t\tGridName="{grid_group_path.rsplit("/", 1)[-1]}"\n'
            f"\t\tXDim={pixels}\n\t\tYDim={pixels}\n"
            f"\t\tUpperLeftPointMtrs=({_packed_dms(west)},{_packed_dms(north)})\n"
            f"\t\tLowerRightMtrs=({_packed_dms(west + TILE_SIZE_DEG)},{_packed_dms(north - TILE_SIZE_DEG)})\n"
            "\t\tProjection=HE5_GCTP_GEO\n\tEND_GROUP=GRID_1\nEND_GROUP=GridStructure\nEND\n"
        )
        file.create_dataset(STRUCT_METADATA_PATH, data=np.bytes_(struct))
    return path
