/** Reads the sky brightness under a point from the same tiles the map draws. */

import type { PMTiles } from "pmtiles";
import { decodeTerrarium, magFromValue, tilePixel } from "./sky";

/**
 * Brightness in mag/arcsec² at a point (EPSG:4326 degrees), read from the deepest
 * zoom of the archive; null where there is no tile or no data.
 */
export async function skyAt(archive: PMTiles, lng: number, lat: number, zoom: number): Promise<number | null> {
  const { x, y, px, py } = tilePixel(lng, lat, zoom);
  const tile = await archive.getZxy(zoom, x, y);
  if (!tile) return null;
  const bitmap = await createImageBitmap(new Blob([tile.data], { type: "image/png" }), {
    colorSpaceConversion: "none",
    premultiplyAlpha: "none",
  });
  const canvas = new OffscreenCanvas(1, 1);
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) throw new Error("no 2D canvas to decode a tile with");
  context.drawImage(bitmap, px, py, 1, 1, 0, 0, 1, 1);
  bitmap.close();
  const [r, g, b] = context.getImageData(0, 0, 1, 1).data as unknown as [number, number, number];
  return magFromValue(decodeTerrarium(r, g, b));
}
