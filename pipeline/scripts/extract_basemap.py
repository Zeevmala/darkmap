"""Copies the basemap tiles for one box out of a Protomaps daily build, for development.

Reads the remote archive with HTTP range requests and writes a small PMTiles file.
The tiles are OpenStreetMap data (ODbL) in the Protomaps schema.

    uv run python scripts/extract_basemap.py https://build.protomaps.com/20261201.pmtiles \
        ../web/public/fixture/basemap.pmtiles 24 25 40 38 8
"""

from __future__ import annotations

import math
import sys
import urllib.request
from functools import lru_cache
from pathlib import Path

from pmtiles.reader import Reader
from pmtiles.tile import zxy_to_tileid
from pmtiles.writer import Writer


def tile_range(west: float, south: float, east: float, north: float, zoom: int) -> tuple[range, range]:
    """Columns and rows of the Web Mercator tiles touching a longitude-latitude box (EPSG:4326)."""
    n: int = 2**zoom

    def column(lon: float) -> int:
        return min(n - 1, max(0, math.floor((lon + 180.0) / 360.0 * n)))

    def row(lat: float) -> int:
        return min(
            n - 1, max(0, math.floor((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n))
        )

    return range(column(west), column(east) + 1), range(row(north), row(south) + 1)


def main(url: str, target: Path, west: float, south: float, east: float, north: float, max_zoom: int) -> None:
    """Write every tile of the box from zoom 0 to ``max_zoom`` to ``target``."""

    @lru_cache(maxsize=256)
    def get_bytes(offset: int, length: int) -> bytes:
        headers = {"Range": f"bytes={offset}-{offset + length - 1}", "User-Agent": "pmtiles-extract"}
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            data: bytes = response.read()
            return data

    reader = Reader(get_bytes)
    header = reader.header()
    tiles: list[tuple[int, bytes]] = []
    for zoom in range(0, max_zoom + 1):
        columns, rows = tile_range(west, south, east, north, zoom)
        for x in columns:
            for y in rows:
                data = reader.get(zoom, x, y)
                if data is not None:
                    tiles.append((zxy_to_tileid(zoom, x, y), data))
    if not tiles:
        raise SystemExit("the archive holds no tiles in that box")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as handle:
        writer = Writer(handle)
        for tile_id, data in sorted(tiles):
            writer.write_tile(tile_id, data)
        writer.finalize(
            {
                "tile_type": header["tile_type"],
                "tile_compression": header["tile_compression"],
                "min_zoom": 0,
                "max_zoom": max_zoom,
                "min_lon_e7": round(west * 1e7),
                "min_lat_e7": round(south * 1e7),
                "max_lon_e7": round(east * 1e7),
                "max_lat_e7": round(north * 1e7),
                "center_zoom": 0,
                "center_lon_e7": round((west + east) / 2 * 1e7),
                "center_lat_e7": round((south + north) / 2 * 1e7),
            },
            reader.metadata(),
        )
    print(f"wrote {len(tiles)} tiles to {target} ({target.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    if len(sys.argv) != 8:
        sys.exit(__doc__)
    box_west, box_south, box_east, box_north = (float(value) for value in sys.argv[3:7])
    main(sys.argv[1], Path(sys.argv[2]), box_west, box_south, box_east, box_north, int(sys.argv[7]))
