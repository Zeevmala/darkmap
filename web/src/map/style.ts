/** Builds the MapLibre style: the night basemap with the sky layer between ground and linework. */

import type { LayerSpecification, StyleSpecification } from "maplibre-gl";
import ramps from "../design/ramps.json";
import { OPENFREEMAP, basemapSources, groundLayers, overLayers } from "./basemap";
import { colorReliefStops } from "./sky";

export const SKY_SOURCE = "sky";
export const SKY_LAYER = "sky-brightness";

export function buildStyle(skyUrl: string, skyMaxZoom: number, skyAttribution: string): StyleSpecification {
  const sky = {
    id: SKY_LAYER,
    type: "color-relief",
    source: SKY_SOURCE,
    paint: {
      "color-relief-color": ["interpolate", ["linear"], ["elevation"], ...colorReliefStops(ramps["seq-nightsky"])],
    },
  } as LayerSpecification;
  return {
    version: 8,
    glyphs: `${OPENFREEMAP}/fonts/{fontstack}/{range}.pbf`,
    sources: {
      ...basemapSources,
      [SKY_SOURCE]: {
        type: "raster-dem",
        url: `pmtiles://${skyUrl}`,
        encoding: "terrarium",
        tileSize: 256,
        maxzoom: skyMaxZoom,
        attribution: `${skyAttribution} | Cloud forecast: <a href="https://open-meteo.com">Open-Meteo</a>`,
      },
    },
    layers: [...groundLayers, sky, ...overLayers],
  };
}
