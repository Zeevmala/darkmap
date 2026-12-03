import { describe, expect, it } from "vitest";
import ramps from "../src/design/ramps.json";
import {
  RAMP_MAGS,
  artificialRatio,
  bortleClass,
  colorReliefStops,
  decodeTerrarium,
  legendPosition,
  magFromValue,
  tilePixel,
} from "../src/map/sky";

describe("tile values", () => {
  it("decodes the pipeline's Terrarium encoding", () => {
    // 21.75 mag -> 2175 -> 2175 + 32768 = 34943 = 136 * 256 + 127
    expect(decodeTerrarium(136, 127, 0)).toBe(2175);
    expect(magFromValue(2175)).toBe(21.75);
    expect(magFromValue(0)).toBeNull();
  });

  it("finds the tile and pixel of a point, across the antimeridian and at the poles", () => {
    expect(tilePixel(0, 0, 0)).toEqual({ x: 0, y: 0, px: 128, py: 128 });
    expect(tilePixel(-180, 0, 1)).toEqual({ x: 0, y: 1, px: 0, py: 0 });
    expect(tilePixel(180, 0, 1).x).toBe(0);
    expect(tilePixel(179.999, 0, 1)).toMatchObject({ x: 1, px: 255 });
    expect(tilePixel(540 - 0.001, 0, 1)).toMatchObject({ x: 1, px: 255 });
    expect(tilePixel(10, 89.9, 3).y).toBe(0);
    expect(tilePixel(10, -89.9, 3)).toMatchObject({ y: 7, py: 255 });
    // 35.5°E 33.5°N at zoom 7: the pixel the pipeline test checks.
    expect(tilePixel(35.5, 33.5, 7)).toMatchObject({ x: 76, y: 51 });
  });
});

describe("what a value means", () => {
  it("classes the sky from 1 to 8", () => {
    expect([22.0, 21.95, 21.8, 21.0, 20.0, 19.2, 18.5, 17.0].map(bortleClass)).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
  });

  it("relates brightness to the natural sky", () => {
    expect(artificialRatio(22)).toBe(0);
    expect(artificialRatio(22 - 2.5 * Math.log10(2))).toBeCloseTo(1, 10);
    expect(artificialRatio(22.3)).toBe(0);
  });
});

describe("colour", () => {
  it("gives the map ascending stops ending transparent at the natural sky", () => {
    const stops = colorReliefStops(ramps["seq-nightsky"]);
    const values = stops.filter((_, i) => i % 2 === 0) as number[];
    expect([...values].sort((a, b) => a - b)).toEqual(values);
    expect(new Set(values).size).toBe(values.length);
    expect(values.at(-1)).toBe(2200);
    expect(stops.at(-1)).toMatch(/, 0\)$/);
    expect(stops[1]).toMatch(/, 0\)$/);
    expect(() => colorReliefStops(["#000000"])).toThrow();
  });

  it("places legend ticks where the ramp puts their colour", () => {
    expect(legendPosition(22)).toBe(0);
    expect(legendPosition(25)).toBe(0);
    expect(legendPosition(17.5)).toBe(1);
    expect(legendPosition(10)).toBe(1);
    RAMP_MAGS.forEach((mag, i) => expect(legendPosition(mag)).toBeCloseTo(i / 8, 10));
    expect(legendPosition(21.8)).toBeCloseTo(1.5 / 8, 10);
  });
});
