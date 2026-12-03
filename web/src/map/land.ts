/**
 * Is a point on land? Answered from the basemap's own `earth` polygons, so the
 * finder agrees with the coastline the reader sees.
 */

import { VectorTile } from "@mapbox/vector-tile";
import { PbfReader } from "pbf";
import type { PMTiles } from "pmtiles";
import { TILE_SIZE, tilePixel } from "./sky";

type Ring = { x: number; y: number }[];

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

/** A land test over one basemap archive. Tiles are fetched once and kept. */
export class LandMask {
  private readonly tiles = new Map<string, Promise<{ extent: number; rings: Ring[] } | null>>();

  constructor(
    private readonly basemap: PMTiles,
    private readonly zoom: number,
  ) {}

  private load(x: number, y: number): Promise<{ extent: number; rings: Ring[] } | null> {
    const key = `${x}/${y}`;
    let tile = this.tiles.get(key);
    if (!tile) {
      tile = this.basemap.getZxy(this.zoom, x, y).then((response) => {
        if (!response) return null;
        const earth = new VectorTile(new PbfReader(response.data)).layers.earth;
        if (!earth) return { extent: 4096, rings: [] };
        const rings: Ring[] = [];
        for (let i = 0; i < earth.length; i += 1) rings.push(...earth.feature(i).loadGeometry());
        return { extent: earth.extent, rings };
      });
      this.tiles.set(key, tile);
    }
    return tile;
  }

  /** True on land, false on water, null where the basemap has no tile to tell. Point in EPSG:4326 degrees. */
  async isLand(lng: number, lat: number): Promise<boolean | null> {
    const { x, y, px, py } = tilePixel(lng, lat, this.zoom);
    const tile = await this.load(x, y);
    if (!tile) return null;
    const scale = tile.extent / TILE_SIZE;
    return insideRings((px + 0.5) * scale, (py + 0.5) * scale, tile.rings);
  }
}
