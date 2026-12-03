/** The card for one inspected point. */

import { artificialRatio, bortleClass, bortleName } from "../map/sky";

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
  root.hidden = false;
}
