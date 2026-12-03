/** The card for one inspected point. */

import type { Site } from "../map/finder";
import { artificialRatio, bortleClass, bortleName } from "../map/sky";
import type { Tonight } from "../sky/tonight";

export const RADII_KM = [50, 100, 200, 300] as const;

function coordinate(value: number, positive: string, negative: string): string {
  return `${Math.abs(value).toFixed(4)}° ${value >= 0 ? positive : negative}`;
}

function ratioText(ratio: number): string {
  if (ratio < 0.01) return "under 1 % of natural";
  if (ratio < 1) return `${Math.round(ratio * 100)} % of natural`;
  return `${ratio.toFixed(ratio < 10 ? 1 : 0)} × natural`;
}

export function renderCard(root: HTMLElement, lng: number, lat: number, mag: number | null): void {
  const where = `${coordinate(lat, "N", "S")}  ${coordinate(lng, "E", "W")}`;
  if (mag === null) {
    root.innerHTML = `<p class="cw-small">No sky-brightness data here.</p><p class="cw-data">${where}</p>`;
  } else {
    const bortle = bortleClass(mag);
    root.innerHTML = `
      <p class="dm-card__value">${mag.toFixed(2)} <span class="dm-card__unit">mag/arcsec²</span></p>
      <dl class="dm-card__rows">
        <dt>Bortle</dt><dd>${bortle === 8 ? "8–9" : bortle} · ${bortleName(bortle)}</dd>
        <dt>Artificial light</dt><dd>${ratioText(artificialRatio(mag))}</dd>
        <dt>Position</dt><dd>${where}</dd>
      </dl>`;
  }
  root.insertAdjacentHTML(
    "beforeend",
    `<dl class="dm-card__rows dm-tonight" id="tonight"></dl>
    <form class="dm-finder" id="finder">
      <label class="cw-small" for="finder-radius">Darkest sky within</label>
      <select class="dm-finder__radius" id="finder-radius" name="radius">
        ${RADII_KM.map((km) => `<option value="${km}"${km === 100 ? " selected" : ""}>${km} km</option>`).join("")}
      </select>
      <button class="cw-button cw-button--primary" type="submit">Find</button>
    </form>
    <ol class="dm-finder__results" id="finder-results" aria-live="polite"></ol>`,
  );
  root.hidden = false;
}

/** Fill the result list under the finder. Distances are straight-line, and say so. */
export function renderSites(root: HTMLElement, sites: readonly Site[], radiusKm: number): void {
  if (sites.length === 0) {
    root.innerHTML = `<li class="dm-finder__empty">No land with sky-brightness data within ${radiusKm} km.</li>`;
    return;
  }
  root.innerHTML =
    sites
      .map((site, i) => {
        const bortle = bortleClass(site.mag);
        return `<li><button type="button" class="dm-finder__site" data-site="${i}">
          <span class="dm-finder__mag">${site.mag.toFixed(2)}</span>
          <span>Bortle ${bortle === 8 ? "8–9" : bortle}</span>
          <span class="dm-finder__distance">${Math.round(site.distanceKm)} km</span>
        </button></li>`;
      })
      .join("") + `<li class="dm-finder__empty">Straight-line distance. Road access is not checked.</li>`;
}


const clock = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });
const percent = (fraction: number): string => `${Math.round(fraction * 100)} %`;

/**
 * Fill the tonight rows. Times are in the reader's own time zone and say so.
 * `cloud` is a fraction, null when the forecast does not cover the night, or undefined while it loads or failed.
 */
export function renderTonight(root: HTMLElement, night: Tonight, cloud: number | null | undefined | "failed"): void {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const dark = night.dark
    ? `${clock.format(night.dark.start)}–${clock.format(night.dark.end)} · ${((night.dark.end.getTime() - night.dark.start.getTime()) / 3600_000).toFixed(1)} h`
    : "The Sun stays within 18° of the horizon";
  const moon = night.dark
    ? `${percent(night.moonLit)} lit · up for ${percent(night.moonUp)} of it`
    : `${percent(night.moonLit)} lit`;
  const clouds =
    cloud === undefined ? "Loading…" : cloud === "failed" ? "Forecast unavailable" : cloud === null ? "No forecast for this night" : `${percent(cloud)} cover (Open-Meteo)`;
  root.innerHTML = `
    <dt>Dark sky</dt><dd>${dark}</dd>
    <dt>Moon</dt><dd>${moon}</dd>
    ${night.dark ? `<dt>Cloud</dt><dd>${clouds}</dd>` : ""}
    <dt>Times</dt><dd>${zone}</dd>`;
}