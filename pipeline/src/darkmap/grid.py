"""A regular latitude-longitude raster grid and distances on the sphere.

CRS: geographic coordinates on a sphere of radius ``EARTH_RADIUS_KM``, read from
EPSG:4326 rasters. Treating WGS 84 latitudes as spherical misplaces distances by
at most 0.3 %, well inside the model's other errors. Rows run north to south,
columns west to east, and coordinates refer to pixel centres.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from darkmap.atmosphere import EARTH_RADIUS_KM, FloatArray


@dataclass(frozen=True)
class GeoGrid:
    """Geometry of an EPSG:4326 raster with square pixels in degrees.

    Attributes:
        west: Longitude of the western edge of the first column, degrees.
        north: Latitude of the northern edge of the first row, degrees.
        pixel_deg: Pixel size in degrees, the same in both directions.
        rows: Number of rows.
        cols: Number of columns.
    """

    west: float
    north: float
    pixel_deg: float
    rows: int
    cols: int

    def __post_init__(self) -> None:
        if self.pixel_deg <= 0 or self.rows <= 0 or self.cols <= 0:
            raise ValueError("a grid needs a positive pixel size and at least one pixel")
        if self.north > 90.0 + 1e-9 or self.south < -90.0 - 1e-9:
            raise ValueError(f"grid runs past a pole: {self.south}..{self.north}")
        if self.cols * self.pixel_deg > 360.0 + 1e-9:
            raise ValueError("grid is wider than the globe")

    @property
    def south(self) -> float:
        """Latitude of the southern edge of the last row, degrees."""
        return self.north - self.rows * self.pixel_deg

    @property
    def wraps(self) -> bool:
        """True when the columns span all 360°, so the last column touches the first."""
        return abs(self.cols * self.pixel_deg - 360.0) < 1e-9

    def row_latitude(self, row: FloatArray) -> FloatArray:
        """Latitude in degrees of the centre of a row index; fractional and out-of-range rows allowed."""
        return self.north - (np.asarray(row, dtype=np.float64) + 0.5) * self.pixel_deg

    def row_area_km2(self, row: FloatArray) -> FloatArray:
        """Area on the sphere of one pixel in a row, km². Zero for rows past a pole."""
        top = np.radians(
            np.clip(self.north - np.asarray(row, dtype=np.float64) * self.pixel_deg, -90.0, 90.0)
        )
        bottom = np.radians(
            np.clip(self.north - (np.asarray(row, dtype=np.float64) + 1.0) * self.pixel_deg, -90.0, 90.0)
        )
        area: FloatArray = EARTH_RADIUS_KM**2 * np.radians(self.pixel_deg) * (np.sin(top) - np.sin(bottom))
        return area


def great_circle_km(lat1_deg: FloatArray, lat2_deg: FloatArray, delta_lon_deg: FloatArray) -> FloatArray:
    """Great-circle distance in km between points given by latitude and longitude difference (haversine)."""
    lat1 = np.radians(lat1_deg)
    lat2 = np.radians(lat2_deg)
    dlon = np.radians(delta_lon_deg)
    a = np.sin(0.5 * (lat2 - lat1)) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(0.5 * dlon) ** 2
    result: FloatArray = 2.0 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    return result
