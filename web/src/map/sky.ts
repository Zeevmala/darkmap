/**
 * The numbers behind the map: how tiles encode sky brightness, how brightness
 * maps to colour, and what a value means to a stargazer.
 *
 * Tiles are Terrarium-encoded; the decoded "elevation" is brightness in
 * hundredths of mag/arcsec², and 0 means no data (see pipeline/src/darkmap/tiles.py).
 */

export const MAG_SCALE = 100;
export const NATURAL_SKY_MAG = 22.0;
export const TILE_SIZE = 256;

/**
 * Brightness at each of the nine nightsky ramp stops, darkest first. Spacing follows
 * the Bortle boundaries, so most of the ramp is spent between 21 and 22 where a
 * stargazer's choice is actually made.
 */
export const RAMP_MAGS = [22.0, 21.9, 21.7, 21.3, 20.5, 19.5, 18.9, 18.4, 17.5] as const;

/** Opacity at each stop: a pristine sky leaves the basemap untouched. */
export const RAMP_ALPHA = [0, 0.5, 0.8, 0.9, 0.94, 0.94, 0.94, 0.94, 0.94] as const;

/** Upper brightness bound (mag/arcsec²) of Bortle classes 8 down to 2; darker than the last is class 1. */
const BORTLE_UPPER = [18.38, 18.94, 19.5, 20.49, 21.69, 21.89, 21.99] as const;

const BORTLE_NAMES = [
  "Excellent dark sky",
  "Truly dark sky",
  "Rural sky",
  "Rural–suburban transition",
  "Suburban sky",
  "Bright suburban sky",
  "Suburban–urban transition",
  "City sky",
] as const;

/** Decode one Terrarium pixel. */
export function decodeTerrarium(r: number, g: number, b: number): number {
  return r * 256 + g + b / 256 - 32768;
}

/** Brightness in mag/arcsec² from a decoded tile value, or null where the tile holds no data. */
export function magFromValue(value: number): number | null {
  return value < 1000 ? null : value / MAG_SCALE;
}

/** Bortle class 1 (darkest) to 8 (classes 8 and 9 cannot be told apart by zenith brightness). */
export function bortleClass(mag: number): number {
  const brighterThan = BORTLE_UPPER.filter((bound) => mag >= bound).length;
  return 8 - brighterThan;
}

export function bortleName(bortle: number): string {
  return BORTLE_NAMES[bortle - 1] ?? "";
}

/** Artificial light as a multiple of the natural sky: 0 is pristine, 1 doubles the sky. */
export function artificialRatio(mag: number): number {
  return Math.max(0, 10 ** (0.4 * (NATURAL_SKY_MAG - mag)) - 1);
}

/** Tile column, row and pixel within it for a point (EPSG:4326 degrees) at a zoom, Web Mercator tiling. */
export function tilePixel(
  lng: number,
  lat: number,
  zoom: number,
): { x: number; y: number; px: number; py: number } {
  const n = 2 ** zoom;
  const wrapped = ((((lng + 180) % 360) + 360) % 360) / 360;
  const clamped = Math.max(-85.0511, Math.min(85.0511, lat));
  const fy = (1 - Math.asinh(Math.tan((clamped * Math.PI) / 180)) / Math.PI) / 2;
  const gx = Math.min(n * TILE_SIZE - 1, Math.floor(wrapped * n * TILE_SIZE));
  const gy = Math.min(n * TILE_SIZE - 1, Math.floor(fy * n * TILE_SIZE));
  return { x: Math.floor(gx / TILE_SIZE), y: Math.floor(gy / TILE_SIZE), px: gx % TILE_SIZE, py: gy % TILE_SIZE };
}

function channels(hex: string): [number, number, number] {
  const value = Number.parseInt(hex.slice(1), 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

/**
 * The `color-relief-color` stops for the sky layer: tile value ascending (bright sky
 * first), each with the ramp colour at that brightness. Values brighter than any real
 * sky (below 16 mag/arcsec²) are transparent, so no-data and its interpolated edge draw nothing.
 */
export function colorReliefStops(ramp: readonly string[]): (number | string)[] {
  if (ramp.length !== RAMP_MAGS.length) throw new Error(`the ramp needs ${RAMP_MAGS.length} stops, got ${ramp.length}`);
  const css = (hex: string, alpha: number): string => {
    const [r, g, b] = channels(hex);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  };
  const brightest = ramp[ramp.length - 1] as string;
  const stops: (number | string)[] = [0, css(brightest, 0), 1600, css(brightest, 0)];
  for (let i = RAMP_MAGS.length - 1; i >= 0; i -= 1) {
    stops.push((RAMP_MAGS[i] as number) * MAG_SCALE, css(ramp[i] as string, RAMP_ALPHA[i] as number));
  }
  return stops;
}

/** Position of a brightness along the legend, 0 (darkest, left) to 1, matching the ramp's stop spacing. */
export function legendPosition(mag: number): number {
  const last = RAMP_MAGS.length - 1;
  if (mag >= RAMP_MAGS[0]) return 0;
  if (mag <= (RAMP_MAGS[last] as number)) return 1;
  for (let i = 0; i < last; i += 1) {
    const a = RAMP_MAGS[i] as number;
    const b = RAMP_MAGS[i + 1] as number;
    if (mag <= a && mag >= b) return (i + (a - mag) / (a - b)) / last;
  }
  return 1;
}
