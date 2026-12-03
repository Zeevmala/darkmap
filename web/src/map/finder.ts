/**
 * The darkest-site finder: the darkest places on land within a distance of
 * a point, ranked from the same value tiles the map draws.
 *
 * Distances are great-circle on a sphere of radius 6371.0088 km, the pipeline's sphere.
 */

import type { PMTiles } from "pmtiles";
import type { LandMask } from "./land";
import { TILE_SIZE, decodeTerrarium, magFromValue, tilePixel } from "./sky";

const EARTH_RADIUS_KM = 6371.0088;
const RAD = Math.PI / 180;

export interface Sample {
  /** Longitude, degrees (EPSG:4326). */
  lng: number;
  /** Latitude, degrees (EPSG:4326). */
  lat: number;
  /** Zenith brightness, mag/arcsec². */
  mag: number;
}

export interface Site extends Sample {
  /** Great-circle distance from the search origin, km. */
  distanceKm: number;
}

export function greatCircleKm(lng1: number, lat1: number, lng2: number, lat2: number): number {
  const dLat = (lat2 - lat1) * RAD;
  const dLng = (lng2 - lng1) * RAD;
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * RAD) * Math.cos(lat2 * RAD) * Math.sin(dLng / 2) ** 2;
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.min(1, Math.sqrt(a)));
}

/** Samples within the radius, darkest first. Brightness is compared to a hundredth of a
 * magnitude, the precision of the tiles; among equally dark places the nearest comes first,
 * so a wide pristine area offers its near edge. */
export function rankWithin(samples: readonly Sample[], origin: { lng: number; lat: number }, radiusKm: number): Site[] {
  return samples
    .map((sample) => ({ ...sample, distanceKm: greatCircleKm(origin.lng, origin.lat, sample.lng, sample.lat) }))
    .filter((site) => site.distanceKm <= radiusKm)
    .sort((a, b) => Math.round(b.mag * 100) - Math.round(a.mag * 100) || a.distanceKm - b.distanceKm);
}

/**
 * The first `count` ranked candidates that are at least `separationKm` from every site
 * already chosen and that `accept` allows (the land test). `accept` is asked only about
 * candidates that would otherwise be chosen.
 */
export async function pickSites(
  ranked: readonly Site[],
  count: number,
  separationKm: number,
  accept: (site: Site) => Promise<boolean> = () => Promise.resolve(true),
): Promise<Site[]> {
  const chosen: Site[] = [];
  for (const candidate of ranked) {
    if (chosen.length === count) break;
    const apart = chosen.every((site) => greatCircleKm(site.lng, site.lat, candidate.lng, candidate.lat) >= separationKm);
    if (apart && (await accept(candidate))) chosen.push(candidate);
  }
  return chosen;
}

/** Longitude and latitude of a pixel centre in a Web Mercator tile. */
export function pixelLngLat(zoom: number, x: number, y: number, px: number, py: number): { lng: number; lat: number } {
  const span = TILE_SIZE * 2 ** zoom;
  const lng = ((x * TILE_SIZE + px + 0.5) / span) * 360 - 180;
  const lat = Math.atan(Math.sinh(Math.PI * (1 - (2 * (y * TILE_SIZE + py + 0.5)) / span))) / RAD;
  return { lng, lat };
}

/** Tiles at a zoom that a circle around a point can touch, wrapping across the antimeridian. */
export function tilesAround(lng: number, lat: number, radiusKm: number, zoom: number): { x: number; y: number }[] {
  const n = 2 ** zoom;
  const dLat = radiusKm / EARTH_RADIUS_KM / RAD;
  const reach = Math.sin(radiusKm / EARTH_RADIUS_KM) / Math.max(Math.cos(lat * RAD), 1e-9);
  const dLng = reach >= 1 ? 180 : Math.asin(reach) / RAD;
  const north = tilePixel(lng, Math.min(85, lat + dLat), zoom).y;
  const south = tilePixel(lng, Math.max(-85, lat - dLat), zoom).y;
  const columns = new Set<number>();
  if (dLng >= 180) for (let x = 0; x < n; x += 1) columns.add(x);
  else {
    const west = Math.floor(((lng - dLng + 180) / 360) * n);
    const east = Math.floor(((lng + dLng + 180) / 360) * n);
    for (let x = west; x <= east; x += 1) columns.add(((x % n) + n) % n);
  }
  const tiles: { x: number; y: number }[] = [];
  for (const x of columns) for (let y = north; y <= south; y += 1) tiles.push({ x, y });
  return tiles;
}

async function tileSamples(archive: PMTiles, zoom: number, x: number, y: number, step: number): Promise<Sample[]> {
  const tile = await archive.getZxy(zoom, x, y);
  if (!tile) return [];
  const bitmap = await createImageBitmap(new Blob([tile.data], { type: "image/png" }), {
    colorSpaceConversion: "none",
    premultiplyAlpha: "none",
  });
  const canvas = new OffscreenCanvas(TILE_SIZE, TILE_SIZE);
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) throw new Error("no 2D canvas to decode a tile with");
  context.drawImage(bitmap, 0, 0);
  bitmap.close();
  const { data } = context.getImageData(0, 0, TILE_SIZE, TILE_SIZE);
  const samples: Sample[] = [];
  for (let py = 0; py < TILE_SIZE; py += step) {
    for (let px = 0; px < TILE_SIZE; px += step) {
      const i = (py * TILE_SIZE + px) * 4;
      const mag = magFromValue(decodeTerrarium(data[i] as number, data[i + 1] as number, data[i + 2] as number));
      if (mag !== null) samples.push({ ...pixelLngLat(zoom, x, y, px, py), mag });
    }
  }
  return samples;
}

/**
 * The `count` darkest places on land within `radiusKm` of a point, read from the archive at `zoom`.
 * A place the basemap cannot classify is kept: unknown is not the same as sea.
 */
export async function findDarkest(
  archive: PMTiles,
  land: LandMask,
  origin: { lng: number; lat: number },
  radiusKm: number,
  zoom: number,
  count = 5,
): Promise<Site[]> {
  const tiles = tilesAround(origin.lng, origin.lat, radiusKm, zoom);
  const batches = await Promise.all(tiles.map(({ x, y }) => tileSamples(archive, zoom, x, y, 2)));
  const ranked = rankWithin(batches.flat(), origin, radiusKm);
  return pickSites(ranked, count, Math.max(10, radiusKm / 5), async (site) => (await land.isLand(site.lng, site.lat)) !== false);
}
