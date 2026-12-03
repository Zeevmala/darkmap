import { describe, expect, it } from "vitest";
import { greatCircleKm, pickSites, pixelLngLat, rankWithin, tilesAround } from "../src/map/finder";
import { insideRings } from "../src/map/land";
import { tilePixel } from "../src/map/sky";

describe("distance", () => {
  it("measures on the sphere, across the antimeridian", () => {
    expect(greatCircleKm(0, 0, 0, 90)).toBeCloseTo((Math.PI * 6371.0088) / 2, 6);
    expect(greatCircleKm(179.9, 10, -179.9, 10)).toBeCloseTo(greatCircleKm(0, 10, 0.2, 10), 9);
  });
});

describe("ranking", () => {
  const origin = { lng: 35, lat: 31 };
  const samples = [
    { lng: 35.0, lat: 31.0, mag: 19.0 },
    { lng: 35.0, lat: 30.5, mag: 21.6 },
    { lng: 35.02, lat: 30.5, mag: 21.7 },
    { lng: 35.0, lat: 30.0, mag: 21.9 },
    { lng: 36.5, lat: 31.0, mag: 21.9 },
    { lng: 35.0, lat: 27.0, mag: 22.0 },
  ];

  it("returns the darkest first, the nearer of equals first, and nothing beyond the radius", async () => {
    const sites = await pickSites(rankWithin(samples, origin, 150), 5, 10);
    expect(sites.map((s) => s.mag)).toEqual([21.9, 21.9, 21.7, 19.0]);
    expect(sites[0]?.lat).toBe(30.0);
    expect(sites[0]?.distanceKm).toBeCloseTo(111.19, 1);
    expect(sites.every((s) => s.distanceKm <= 150)).toBe(true);
  });

  it("keeps sites apart: the 21.6 beside the 21.7 is dropped", async () => {
    const sites = await pickSites(rankWithin(samples, origin, 150), 5, 10);
    expect(sites.some((s) => s.mag === 21.6)).toBe(false);
  });

  it("skips what the land test rejects and takes the next darkest instead", async () => {
    const east = (site: { lng: number }): Promise<boolean> => Promise.resolve(site.lng < 36);
    const sites = await pickSites(rankWithin(samples, origin, 150), 2, 10, east);
    expect(sites.map((s) => [s.mag, s.lng])).toEqual([[21.9, 35.0], [21.7, 35.02]]);
  });

  it("stops at the count and copes with nothing in range", async () => {
    expect(await pickSites(rankWithin(samples, origin, 150), 2, 10)).toHaveLength(2);
    expect(rankWithin(samples, { lng: -100, lat: 0 }, 50)).toEqual([]);
    expect(await pickSites([], 5, 10)).toEqual([]);
  });
});

describe("land test", () => {
  const square = (x0: number, y0: number, x1: number, y1: number) => [
    { x: x0, y: y0 }, { x: x1, y: y0 }, { x: x1, y: y1 }, { x: x0, y: y1 }, { x: x0, y: y0 },
  ];

  it("is inside a polygon, outside its hole, and outside everything", () => {
    const island = [square(0, 0, 100, 100), square(40, 40, 60, 60)];
    expect(insideRings(10, 10, island)).toBe(true);
    expect(insideRings(50, 50, island)).toBe(false);
    expect(insideRings(150, 50, island)).toBe(false);
    expect(insideRings(50, 50, [])).toBe(false);
  });
});

describe("tiles", () => {
  it("round-trips pixel centres through the tiling", () => {
    const { lng, lat } = pixelLngLat(7, 76, 51, 100, 200);
    expect(tilePixel(lng, lat, 7)).toEqual({ x: 76, y: 51, px: 100, py: 200 });
  });

  it("covers the circle, wrapping across the antimeridian and widening toward the pole", () => {
    const columns = (tiles: { x: number }[]): number[] => [...new Set(tiles.map((t) => t.x))].sort((a, b) => a - b);
    expect(columns(tilesAround(179.9, 0, 200, 6))).toEqual([0, 63]);
    expect(columns(tilesAround(35, 31, 100, 6))).toEqual([38]);
    // Tile 38 spans 33.75-39.375°E; 300 km at 31°N is 3.15°, reaching west into tile 37 only.
    expect(columns(tilesAround(35, 31, 300, 6))).toEqual([37, 38]);
    expect(columns(tilesAround(11.25, 0, 300, 4))).toEqual([8]);
    expect(columns(tilesAround(11.25, 80, 300, 4))).toEqual([7, 8, 9]);
    expect(columns(tilesAround(0, 89.9, 300, 3))).toHaveLength(8);
  });
});
