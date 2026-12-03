/** The legend: the continuous ramp with brightness ticks and Bortle classes at their true positions. */

import { legendPosition } from "../map/sky";

const TICKS = [22, 21, 20, 19, 18] as const;
/** Midpoints of Bortle classes that are wide enough on the ramp to label. */
const CLASS_LABELS: readonly [number, number][] = [
  [1, 22.0],
  [3, 21.8],
  [4, 21.1],
  [5, 20.0],
  [6, 19.2],
  [8, 17.9],
];

export function renderLegend(root: HTMLElement): void {
  const at = (mag: number): string => `${(legendPosition(mag) * 100).toFixed(1)}%`;
  root.innerHTML = `
    <p class="cw-legend__title">Zenith sky brightness, mag/arcsec²</p>
    <div class="dm-legend__classes" aria-hidden="true">
      ${CLASS_LABELS.map(([bortle, mag]) => `<span style="inset-inline-start: ${at(mag)}">${bortle}</span>`).join("")}
    </div>
    <div class="cw-legend__ramp cw-legend__ramp--continuous cw-legend__ramp--nightsky"></div>
    <div class="cw-legend__scale dm-legend__ticks">
      ${TICKS.map((mag) => `<span style="inset-inline-start: ${at(mag)}">${mag}</span>`).join("")}
    </div>
    <p class="dm-legend__note">Darker sky to the left; numbers above the ramp are Bortle classes. 22 is a sky with no artificial light.</p>`;
}
