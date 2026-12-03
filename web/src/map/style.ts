/** Builds the MapLibre style: Cartowolf night basemap with the sky layer between ground and linework. */

import { layers } from "@protomaps/basemaps";
import type { LayerSpecification, StyleSpecification } from "maplibre-gl";
import flavors from "../design/protomaps-flavors.json";
import ramps from "../design/ramps.json";
import { colorReliefStops } from "./sky";

export const SKY_SOURCE = "sky";
export const SKY_LAYER = "sky-brightness";
const ASSETS = "https://protomaps.github.io/basemaps-assets";

/** Basemap layers drawn under the sky: ground fills only. Everything else reads on top of it. */
function isGround(layer: LayerSpecification): boolean {
  return layer.type === "background" || layer.type === "fill";
}

export function buildStyle(
  basemapUrl: string,
  skyUrl: string,
  skyMaxZoom: number,
  skyAttribution: string,
): StyleSpecification {
  const basemap = layers("basemap", flavors["dark-night"], { lang: "en" }) as LayerSpecification[];
  const sky: LayerSpecification = {
    id: SKY_LAYER,
    type: "color-relief",
    source: SKY_SOURCE,
    paint: {
      "color-relief-color": ["interpolate", ["linear"], ["elevation"], ...colorReliefStops(ramps["seq-nightsky"])],
    },
  } as LayerSpecification;
  return {
    version: 8,
    glyphs: `${ASSETS}/fonts/{fontstack}/{range}.pbf`,
    sprite: `${ASSETS}/sprites/v4/dark`,
    sources: {
      basemap: {
        type: "vector",
        url: `pmtiles://${basemapUrl}`,
        attribution:
          '<a href="https://protomaps.com">Protomaps</a> © <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>',
      },
      [SKY_SOURCE]: {
        type: "raster-dem",
        url: `pmtiles://${skyUrl}`,
        encoding: "terrarium",
        tileSize: 256,
        maxzoom: skyMaxZoom,
        attribution: `${skyAttribution} | Cloud forecast: <a href="https://open-meteo.com">Open-Meteo</a>`,
      },
    },
    layers: [...basemap.filter(isGround), sky, ...basemap.filter((layer) => !isGround(layer))],
  };
}
