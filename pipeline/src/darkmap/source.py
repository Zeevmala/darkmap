"""Night-lights input: one tile of NASA Black Marble VNP46A4, the annual composite.

``read_vnp46a4_tile`` opens one ``.h5`` tile and returns upward radiance in
nW·cm⁻²·sr⁻¹ on the package's EPSG:4326 grid (pixel centres, rows north to
south), with NaN wherever the product holds no trustworthy value: the fill
value, or a quality code the caller did not accept. Radiance is an input to
``darkmap.propagate``; it is never sky brightness.

Everything this module assumes about the product is in the constants below,
each with its source. The primary documents (Black Marble User Guide,
Collection 2.0, 2024; LAADS DAAC product page and file specification for
VNP46A4) could not be opened from the build session, so "search excerpt" means
the fact was read in a web-search excerpt of that document, not in the
document itself, and "not verified against the user guide" means no excerpt
confirmed it. None of it has been checked against a real tile yet.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import h5py
import numpy as np
from numpy.typing import NDArray

from darkmap.atmosphere import FloatArray
from darkmap.grid import GeoGrid

# --- Product facts -----------------------------------------------------------------------------

PRODUCT = "VNP46A4"
"""Short name: VIIRS/NPP Lunar BRDF-Adjusted Nighttime Lights Yearly L3 Global 15 arc-second
Linear Lat Lon Grid. Source: LAADS DAAC product page title (search excerpt)."""

FILE_NAME_PATTERN = re.compile(
    r"^(?P<product>[A-Z0-9]+)\.A(?P<date>\d{7})\.h(?P<h>\d{2})v(?P<v>\d{2})\.\d{3}\..+\.h5$"
)
"""``VNP46A4.AYYYYDDD.hXXvYY.CCC.YYYYDDDHHMMSS.h5``. Source: LAADS DAAC product page, naming
convention (search excerpt)."""

TILE_SIZE_DEG = 10.0
"""Tiles are 10° × 10°. Source: Black Marble User Guide, "non-overlapping Land tiles which measure
approximately 10°×10°" (search excerpt)."""

PIXEL_ARCSEC = 15.0
"""Pixel size, arc-seconds. Source: product name and user guide, "15 arc-second geographic linear
latitude/longitude grid" (search excerpt)."""

TILE_PIXELS = 2400
"""Pixels along each side of a tile: 10° / 15″. Arithmetic from the two facts above; the number
itself is not verified against the user guide."""

H_TILES = 36
V_TILES = 18
"""Tile indices: h counts east from 180°W, v counts south from 90°N, so h = (180 + lon) / 10 and
v = (90 − lat) / 10. Source: NASA Black Marble training slides, 2020 (search excerpt). The counts
36 and 18 follow from 360° and 180° in 10° steps; not verified against the user guide."""

GRID_GROUP_PATH = "HDFEOS/GRIDS/VIIRS_Grid_DNB_2d"
"""HDF-EOS5 grid group of the monthly and yearly composites. Source: a University of Miami data
catalogue entry for VNP46A4 (search excerpt), not the user guide: not verified against the user
guide. The daily products use another grid name, which is how they are told apart here."""

DATA_FIELDS_GROUP_NAMES = ("Data Fields", "Data_Fields")
"""Name of the data-fields group under the grid. "Data Fields" is the HDF-EOS5 convention; the
catalogue entry above prints "Data_Fields". Both are accepted. Not verified against the user guide."""

STRUCT_METADATA_PATH = "HDFEOS INFORMATION/StructMetadata.0"
"""HDF-EOS5 structural metadata: grid size and corners. HDF-EOS5 convention; its presence in
VNP46A4 is not verified against the user guide, so it is checked only when present."""

LAYERS = (
    "AllAngle_Composite_Snow_Free",
    "NearNadir_Composite_Snow_Free",
    "OffNadir_Composite_Snow_Free",
    "AllAngle_Composite_Snow_Covered",
    "NearNadir_Composite_Snow_Covered",
    "OffNadir_Composite_Snow_Covered",
)
"""Radiance composites, nW·cm⁻²·sr⁻¹. The three snow-free names: Black Marble User Guide,
Collection 2.0, Table 11 and file metadata (search excerpts). The three snow-covered names follow
the same pattern and are not verified against the user guide."""

DEFAULT_LAYER = "AllAngle_Composite_Snow_Free"
"""All view angles, snow-free period. See docs/brain/DECISIONS.md, 2026-12-26."""

QUALITY_SUFFIX = "_Quality"
"""Each composite has a companion quality layer. That it exists: LAADS DAAC product page, "Quality
flag of temporal radiance composite using all observations during snow-free period" (search
excerpt). The dataset name ``<layer>_Quality``: not verified against the user guide."""

RADIANCE_FILL_VALUE = -999.9
"""Fill of the 32-bit float radiance layers in Collection 2.0, used only when a float layer carries
no ``_FillValue`` attribute. Source: user guide, Collection 2.0, file metadata
"AllAngle_Composite_Snow_Free:_FillValue = -999.9f" (search excerpt). Version 1 stored 16-bit
integers with a scale factor of 0.1 and another fill, so integer layers must carry the attribute."""

QUALITY_GOOD = 0
QUALITY_POOR = 1
QUALITY_GAP_FILLED = 2
QUALITY_FILL_VALUE = 255
"""Quality codes: 0 good quality, 1 poor quality, 2 gap filled, 255 fill. Source: user guide,
Collection 2.0, Table 12 (search excerpt). Version 1.3 defines good as more than 3 observations in
the composite and poor as 3 or fewer."""

QUALITY_CODES = (QUALITY_GOOD, QUALITY_POOR, QUALITY_GAP_FILLED)

LAND_WATER_LAYER = "Land_Water_Mask"
LAND_WATER_FILL_VALUE = 255
LAND_WATER_LAND_CODES = (0, 1)
"""Land/water codes: 0 land and desert, 1 land no desert, 2 inland water, 3 sea water, 5 coastal;
fill 255. Source: user guide, Collection 2.0, file metadata "Land_Water_Mask:Description" (search
excerpt)."""

FILL_ATTRIBUTE = "_FillValue"
"""Source: user guide file metadata listings (search excerpt)."""

SCALE_ATTRIBUTE = "scale_factor"
OFFSET_ATTRIBUTE = "add_offset"
"""CF-convention names, used by the daily Black Marble products. That the yearly product uses the
same names is not verified against the user guide; when absent, scale 1 and offset 0 apply, which
is right for the float radiance of Collection 2.0."""

SHORT_NAME_ATTRIBUTE = "ShortName"
TILE_NUMBER_ATTRIBUTES = ("HorizontalTileNumber", "VerticalTileNumber")
"""Root attributes checked only when present. Not verified against the user guide."""

LATITUDE_DATASET = "lat"
LONGITUDE_DATASET = "lon"
"""One-dimensional coordinate datasets in the data-fields group, checked only when present. The
user guide lists latitude and longitude among the layers (search excerpt); the dataset names and
whether they hold pixel centres or edges are not verified against the user guide, so a value
within one pixel of the expected edge is accepted."""

# -----------------------------------------------------------------------------------------------


class NotVnp46a4Error(ValueError):
    """The file is not a VNP46A4 tile, or not one this reader can trust."""


@dataclass(frozen=True)
class RadianceTile:
    """One tile of upward radiance.

    Attributes:
        radiance: nW·cm⁻²·sr⁻¹, float64, shape ``(grid.rows, grid.cols)``; NaN where there is no
            accepted value. NaN means unknown, not dark.
        grid: Geometry of the tile: EPSG:4326, pixel centres, rows north to south.
        layer: Name of the composite that was read.
        h: Horizontal tile index, counted east from 180°W.
        v: Vertical tile index, counted south from 90°N.
    """

    radiance: FloatArray
    grid: GeoGrid
    layer: str
    h: int
    v: int

    @property
    def valid(self) -> NDArray[np.bool_]:
        """True where the radiance is an accepted measurement."""
        result: NDArray[np.bool_] = np.isfinite(self.radiance)
        return result


def tile_grid(h: int, v: int, tile_pixels: int = TILE_PIXELS) -> GeoGrid:
    """Grid of tile ``hXXvYY``: its north-west corner is (10·h − 180)°E, (90 − 10·v)°N."""
    if not (0 <= h < H_TILES and 0 <= v < V_TILES):
        raise ValueError(f"tile h{h:02d}v{v:02d} is off the globe: h is 0..35, v is 0..17")
    return GeoGrid(
        west=-180.0 + TILE_SIZE_DEG * h,
        north=90.0 - TILE_SIZE_DEG * v,
        pixel_deg=TILE_SIZE_DEG / tile_pixels,
        rows=tile_pixels,
        cols=tile_pixels,
    )


def _text(value: Any) -> str:
    """An HDF5 attribute or scalar dataset as text, whatever string type it was stored in."""
    item = np.asarray(value).reshape(-1)[0] if np.asarray(value).size else b""
    return item.decode("utf-8", "replace") if isinstance(item, bytes) else str(item)


def _number(attributes: Any, name: str, default: float) -> float:
    """A numeric attribute as a float, or ``default`` when the dataset does not carry it."""
    if name not in attributes:
        return default
    return float(np.asarray(attributes[name]).reshape(-1)[0])


def _array(fields: Any, name: str, shape: tuple[int, int], path: Path) -> tuple[NDArray[Any], Any]:
    """A two-dimensional dataset of the tile's shape and its attributes."""
    if name not in fields or not isinstance(fields[name], h5py.Dataset):
        raise NotVnp46a4Error(f"{path.name}: no dataset {name!r} in {fields.name!r}")
    dataset = fields[name]
    if dataset.shape != shape:
        raise NotVnp46a4Error(
            f"{path.name}: {name} has shape {dataset.shape}, a tile is {shape[0]} × {shape[1]}"
        )
    values: NDArray[Any] = np.asarray(dataset[()])
    return values, dataset.attrs


def _packed_degrees(packed: str) -> float:
    """Degrees from HDF-EOS packed DDDMMMSSS.SS, the form StructMetadata writes corners in."""
    value = float(packed)
    magnitude = abs(value)
    degrees = np.floor(magnitude / 1e6)
    minutes = np.floor(magnitude / 1e3) % 1000.0
    seconds = magnitude % 1000.0
    return float(np.copysign(degrees + minutes / 60.0 + seconds / 3600.0, value))


def _check_georeferencing(file: Any, fields: Any, grid: GeoGrid, tile: str, path: Path) -> None:
    """Compare whatever the file says about its own position with the tile named in the file name."""
    east = grid.west + grid.cols * grid.pixel_deg
    described: list[tuple[str, float, float]] = []  # what, value in the file, value from the tile name

    for name, start, end, count in (
        (LATITUDE_DATASET, grid.north, grid.south, grid.rows),
        (LONGITUDE_DATASET, grid.west, east, grid.cols),
    ):
        if name in fields and isinstance(fields[name], h5py.Dataset) and fields[name].ndim == 1:
            values = np.asarray(fields[name][()], dtype=np.float64)
            if values.shape != (count,):
                raise NotVnp46a4Error(
                    f"{path.name}: {name} has {values.size} values, tile {tile} has {count}"
                )
            described += [
                (f"first {name}", float(values[0]), start),
                (f"last {name}", float(values[-1]), end),
            ]

    for attribute, index in zip(TILE_NUMBER_ATTRIBUTES, (tile[1:3], tile[4:6]), strict=True):
        if attribute in file.attrs and int(float(_text(file.attrs[attribute]))) != int(index):
            raise NotVnp46a4Error(
                f"{path.name}: {attribute} is {_text(file.attrs[attribute])}, the file name says {tile}"
            )

    if STRUCT_METADATA_PATH in file:
        struct = _text(file[STRUCT_METADATA_PATH][()])
        for key, count in (("XDim", grid.cols), ("YDim", grid.rows)):
            found = re.search(rf"\b{key}=(\d+)", struct)
            if found and int(found.group(1)) != count:
                raise NotVnp46a4Error(f"{path.name}: StructMetadata {key} is {found.group(1)}, not {count}")
        corner = re.search(r"UpperLeftPointMtrs=\(([-+\d.]+),([-+\d.]+)\)", struct)
        if corner:
            described += [
                ("StructMetadata west edge", _packed_degrees(corner.group(1)), grid.west),
                ("StructMetadata north edge", _packed_degrees(corner.group(2)), grid.north),
            ]

    for what, in_file, expected in described:
        if abs(in_file - expected) > grid.pixel_deg * (1.0 + 1e-6):
            raise NotVnp46a4Error(
                f"{path.name}: {what} is {in_file:.6f}°, but tile {tile} named in the file name "
                f"puts it at {expected:.6f}°"
            )


def read_vnp46a4_tile(
    path: str | Path,
    layer: str = DEFAULT_LAYER,
    *,
    accept_quality: Collection[int] = (QUALITY_GOOD,),
    accept_land_water: Collection[int] | None = None,
    tile_pixels: int = TILE_PIXELS,
) -> RadianceTile:
    """Read one composite of one VNP46A4 tile as radiance with NaN where it is not to be trusted.

    A pixel is kept when its stored value is not the fill value, its quality code is one of
    ``accept_quality``, and, if ``accept_land_water`` is given, its land/water code is one of
    those. The fill value, scale factor and offset come from the dataset's own attributes;
    radiance is ``stored · scale_factor + add_offset``.

    Args:
        path: The ``.h5`` file, under the name it was distributed with: the tile indices and the
            product name are read from it.
        layer: One of ``LAYERS``.
        accept_quality: Quality codes to keep, from ``QUALITY_CODES``. Default: good quality only.
        accept_land_water: Land/water codes to keep, e.g. ``LAND_WATER_LAND_CODES``; ``None``
            leaves the land/water mask unread.
        tile_pixels: Pixels along a tile's side. Anything but the default is for synthetic test
            tiles.

    Raises:
        NotVnp46a4Error: The file is not a VNP46A4 tile, lacks a needed layer, or describes a
            position or size other than that of the tile in its name.
        ValueError: ``layer`` or ``accept_quality`` is not one the product defines.
    """
    path = Path(path)
    if layer not in LAYERS:
        raise ValueError(f"unknown layer {layer!r}; VNP46A4 composites are {', '.join(LAYERS)}")
    accepted = sorted(set(accept_quality))
    if not accepted or any(code not in QUALITY_CODES for code in accepted):
        raise ValueError(f"accept_quality must name quality codes from {QUALITY_CODES}, got {accepted}")

    name = FILE_NAME_PATTERN.match(path.name)
    if name is None or name["product"] != PRODUCT:
        raise NotVnp46a4Error(
            f"{path.name}: not a {PRODUCT} file name ({PRODUCT}.AYYYYDDD.hXXvYY.CCC.<production time>.h5)"
        )
    h, v = int(name["h"]), int(name["v"])
    tile = f"h{h:02d}v{v:02d}"
    try:
        grid = tile_grid(h, v, tile_pixels)
    except ValueError as error:
        raise NotVnp46a4Error(f"{path.name}: {error}") from error
    shape = (grid.rows, grid.cols)

    try:
        file = h5py.File(path, "r")
    except OSError as error:
        raise NotVnp46a4Error(f"{path.name}: cannot be opened as HDF5 ({error})") from error
    with file:
        named = SHORT_NAME_ATTRIBUTE in file.attrs
        short_name = _text(file.attrs[SHORT_NAME_ATTRIBUTE]) if named else PRODUCT
        if short_name != PRODUCT:
            raise NotVnp46a4Error(f"{path.name}: {SHORT_NAME_ATTRIBUTE} is {short_name!r}, not {PRODUCT}")
        grid_group = file.get(GRID_GROUP_PATH)
        fields = next(
            (
                grid_group[group]
                for group in DATA_FIELDS_GROUP_NAMES
                if grid_group is not None and group in grid_group
            ),
            None,
        )
        if not isinstance(fields, h5py.Group):
            raise NotVnp46a4Error(
                f"{path.name}: no group {GRID_GROUP_PATH}/{DATA_FIELDS_GROUP_NAMES[0]}; "
                f"this is not the {PRODUCT} layout"
            )

        stored, attributes = _array(fields, layer, shape, path)
        quality, quality_attributes = _array(fields, layer + QUALITY_SUFFIX, shape, path)
        _check_georeferencing(file, fields, grid, tile, path)

        is_float = bool(np.issubdtype(stored.dtype, np.floating))
        if not is_float and FILL_ATTRIBUTE not in attributes:
            raise NotVnp46a4Error(
                f"{path.name}: {layer} is stored as {stored.dtype} without a {FILL_ATTRIBUTE} attribute, "
                "so its missing pixels cannot be told from measurements"
            )
        fill = _number(attributes, FILL_ATTRIBUTE, RADIANCE_FILL_VALUE)
        scale = _number(attributes, SCALE_ATTRIBUTE, 1.0)
        offset = _number(attributes, OFFSET_ATTRIBUTE, 0.0)
        raw = stored.astype(np.float64)
        keep = np.isfinite(raw) & ~np.isclose(raw, fill)

        quality_fill = _number(quality_attributes, FILL_ATTRIBUTE, float(QUALITY_FILL_VALUE))
        keep &= np.isin(quality, accepted) & (quality != quality_fill)

        if accept_land_water is not None:
            land_water, land_water_attributes = _array(fields, LAND_WATER_LAYER, shape, path)
            land_water_fill = _number(land_water_attributes, FILL_ATTRIBUTE, float(LAND_WATER_FILL_VALUE))
            keep &= np.isin(land_water, sorted(set(accept_land_water))) & (land_water != land_water_fill)

    radiance: FloatArray = np.where(keep, raw * scale + offset, np.nan)
    return RadianceTile(radiance=radiance, grid=grid, layer=layer, h=h, v=v)
