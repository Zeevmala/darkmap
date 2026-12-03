import { describe, expect, it } from "vitest";
import { meanCloud, tonight } from "../src/sky/tonight";

describe("tonight", () => {
  it("finds the dark period in the Negev in December", () => {
    // Mitzpe Ramon, 3 December: sunset about 14:37 UTC, astronomical dusk some 80 minutes later.
    const result = tonight(new Date("2026-12-03T10:00:00Z"), 30.61, 34.8);
    expect(result.dark).not.toBeNull();
    const start = result.dark?.start.getTime() ?? 0;
    const hours = ((result.dark?.end.getTime() ?? 0) - start) / 3600_000;
    expect(start).toBeGreaterThan(Date.parse("2026-12-03T15:40:00Z"));
    expect(start).toBeLessThan(Date.parse("2026-12-03T16:15:00Z"));
    expect(hours).toBeGreaterThan(10.5);
    expect(hours).toBeLessThan(11.8);
  });

  it("starts now when it is already dark", () => {
    const now = new Date("2026-12-03T22:00:00Z");
    expect(tonight(now, 30.61, 34.8).dark?.start).toEqual(now);
  });

  it("reports no darkness under the midnight sun", () => {
    expect(tonight(new Date("2026-06-21T12:00:00Z"), 69.65, 18.96).dark).toBeNull();
  });

  it("tracks the Moon: nearly new on 9 December 2026, nearly full on the 24th", () => {
    expect(tonight(new Date("2026-12-09T10:00:00Z"), 30.61, 34.8).moonLit).toBeLessThan(0.04);
    const full = tonight(new Date("2026-12-23T10:00:00Z"), 30.61, 34.8);
    expect(full.moonLit).toBeGreaterThan(0.96);
    expect(full.moonUp).toBeGreaterThan(0.8);
  });
});

describe("cloud cover", () => {
  const times = ["2026-12-03T15:00", "2026-12-03T16:00", "2026-12-03T17:00", "2026-12-03T18:00"];

  it("averages the hours that overlap the period", () => {
    const start = new Date("2026-12-03T16:30:00Z");
    const end = new Date("2026-12-03T17:30:00Z");
    expect(meanCloud(times, [100, 20, 40, 100], start, end)).toBeCloseTo(0.3, 10);
  });

  it("skips missing hours and says so when none are left", () => {
    const start = new Date("2026-12-03T16:00:00Z");
    const end = new Date("2026-12-03T18:00:00Z");
    expect(meanCloud(times, [0, null, 50, 0], start, end)).toBeCloseTo(0.5, 10);
    expect(meanCloud(times, [0, 0, 0, 0], new Date("2027-01-01T00:00:00Z"), new Date("2027-01-01T05:00:00Z"))).toBeNull();
    expect(meanCloud([], [], start, end)).toBeNull();
  });
});
