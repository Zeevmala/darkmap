/**
 * Tonight at a place: when the sky is astronomically dark (Sun more than 18° below
 * the horizon), and how much the Moon intrudes. Computed locally with astronomy-engine.
 */

import { Body, Equator, Horizon, Illumination, Observer, SearchAltitude } from "astronomy-engine";

const ASTRONOMICAL_DUSK_DEG = -18;
const STEP_MS = 10 * 60 * 1000;

export interface Tonight {
  /** The next (or current) astronomically dark period, or null when the Sun never gets that low. */
  dark: { start: Date; end: Date } | null;
  /** Fraction of the Moon's disc that is lit, 0 to 1, at the middle of the dark period (or now). */
  moonLit: number;
  /** Fraction of the dark period with the Moon above the horizon, 0 to 1; 0 when there is no dark period. */
  moonUp: number;
}

function altitude(body: Body, observer: Observer, date: Date): number {
  const equator = Equator(body, date, observer, true, true);
  return Horizon(date, observer, equator.ra, equator.dec, "normal").altitude;
}

/** Position in EPSG:4326 degrees; `now` is any instant, the result does not depend on a time zone. */
export function tonight(now: Date, lat: number, lng: number): Tonight {
  const observer = new Observer(lat, lng, 0);
  const alreadyDark = altitude(Body.Sun, observer, now) < ASTRONOMICAL_DUSK_DEG;
  const start = alreadyDark
    ? now
    : (SearchAltitude(Body.Sun, observer, -1, now, 1, ASTRONOMICAL_DUSK_DEG)?.date ?? null);
  const end = start ? (SearchAltitude(Body.Sun, observer, +1, start, 1, ASTRONOMICAL_DUSK_DEG)?.date ?? null) : null;
  if (!start || !end) return { dark: null, moonLit: Illumination(Body.Moon, now).phase_fraction, moonUp: 0 };

  let up = 0;
  let steps = 0;
  for (let t = start.getTime(); t <= end.getTime(); t += STEP_MS) {
    steps += 1;
    if (altitude(Body.Moon, observer, new Date(t)) > 0) up += 1;
  }
  const middle = new Date((start.getTime() + end.getTime()) / 2);
  return { dark: { start, end }, moonLit: Illumination(Body.Moon, middle).phase_fraction, moonUp: up / steps };
}

/** Mean cloud cover (0 to 1) over a period from Open-Meteo's hourly forecast, or null when it has no hours there. */
export async function cloudCover(lat: number, lng: number, start: Date, end: Date): Promise<number | null> {
  const url = new URL("https://api.open-meteo.com/v1/forecast");
  url.search = new URLSearchParams({
    latitude: lat.toFixed(3),
    longitude: lng.toFixed(3),
    hourly: "cloud_cover",
    forecast_days: "3",
    timezone: "UTC",
  }).toString();
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Open-Meteo answered ${response.status}`);
  const body = (await response.json()) as { hourly?: { time?: string[]; cloud_cover?: (number | null)[] } };
  return meanCloud(body.hourly?.time ?? [], body.hourly?.cloud_cover ?? [], start, end);
}

/** Mean of the hourly values (percent) whose hour overlaps the period; times are UTC without a zone suffix. */
export function meanCloud(
  times: readonly string[],
  cover: readonly (number | null)[],
  start: Date,
  end: Date,
): number | null {
  let total = 0;
  let count = 0;
  times.forEach((time, i) => {
    const hour = Date.parse(`${time}:00Z`);
    const value = cover[i];
    if (value !== null && value !== undefined && hour + 3600_000 > start.getTime() && hour < end.getTime()) {
      total += value;
      count += 1;
    }
  });
  return count === 0 ? null : total / count / 100;
}
