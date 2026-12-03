/**
 * Is a point on land? Answered from the basemap's own `water` polygons, so the
 * finder agrees with the coastline the reader sees.
 */

import { VectorTile } from "@mapbox/vector-tile";
import { PbfReader } from "pbf";
import { TILE_SIZE, tilePixel } from "./sky";

type Ring = { x: number; y: number }[];
type WaterTile = { extent: number; rings: Ring[] } | null;

/** Even-odd test of a point against a set of rings: holes and overlapping parts need no special case. */
export function insideRings(x: number, y: number, rings: readonly Ring[]): boolean {
  let inside = false;
  for (const ring of rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
      const a = ring[i] as { x: number; y: number };
      const b = ring[j] as { x: number; y: number };
      if (a.y > y !== b.y > y && x < ((b.x - a.x) * (y - a.y)) / (b.y - a.y) + a.x) inside = !inside;
    }
  }
  return inside;
}

/** The water polygons of one OpenMapTiles vector tile, in tile coordinates. */
export function waterRings(data: ArrayBuffer): { extent: number; rings: Ring[] } {
  const water = new VectorTile(new PbfReader(data)).layers.water;
  if (!water) return { extent: 4096, rings: [] };
  const rings: Ring[] = [];
  for (let i = 0; i < water.length; i += 1) rings.push(...water.feature(i).loadGeometry());
  return { extent: water.extent, rings };
}

/** A land test over the basemap's vector tiles at one zoom. Tiles are fetched once and kept. */
export class LandMask {
  private readonly tiles = new Map<string, Promise<WaterTile>>();

  /** `template` is a `{z}/{x}/{y}` tile URL, as a TileJSON lists it. */
  constructor(
    private readonly template: string,
    private readonly zoom: number,
  ) {}

  private load(x: number, y: number): Promise<WaterTile> {
    const key = `${x}/${y}`;
    let tile = this.tiles.get(key);
    if (!tile) {
      const url = this.template.replace("{z}", String(this.zoom)).replace("{x}", String(x)).replace("{y}", String(y));
      tile = fetch(url)
        .then((response) => (response.ok ? response.arrayBuffer() : null))
        .then((data) => (data ? waterRings(data) : null))
        .catch(() => null);
      this.tiles.set(key, tile);
    }
    return tile;
  }

  /** True on land, false on water, null where the basemap could not be read. Point in EPSG:4326 degrees. */
  async isLand(lng: number, lat: number): Promise<boolean | null> {
    const { x, y, px, py } = tilePixel(lng, lat, this.zoom);
    const tile = await this.load(x, y);
    if (!tile) return null;
    const scale = tile.extent / TILE_SIZE;
    return !insideRings((px + 0.5) * scale, (py + 0.5) * scale, tile.rings);
  }
}
