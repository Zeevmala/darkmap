/**
 * The night basemap: a Cartowolf style written for the OpenMapTiles schema that
 * OpenFreeMap serves without a key, plus an optional satellite layer.
 *
 * Ground layers sit under the sky raster; linework and labels sit over it.
 */

import type { LayerSpecification, SourceSpecification } from "maplibre-gl";
import tokens from "../design/tokens.json";

export const BASEMAP_SOURCE = "basemap";
export const SATELLITE_SOURCE = "satellite";
export const SATELLITE_LAYER = "satellite";
export const TERRAIN_SOURCE = "terrain";
export const OPENFREEMAP = "https://tiles.openfreemap.org";
const FONT = ["Noto Sans Regular"];
const FONT_ITALIC = ["Noto Sans Italic"];

const night = tokens.dark;
const c = {
  land: night["cw-map-night-land"],
  water: night["cw-map-night-water"],
  green: night["cw-map-night-greenspace"],
  roadMinor: night["cw-map-night-road-minor"],
  roadMajor: night["cw-map-night-road-major"],
  motorway: night["cw-map-night-road-motorway"],
  rail: night["cw-map-night-rail"],
  boundary: night["cw-map-night-boundary"],
  label: night["cw-map-night-label"],
  halo: night["cw-map-night-label-halo"],
  labelWater: night["cw-map-night-label-water"],
  minorLabel: night["cw-map-night-poi"],
};

export const basemapSources: Record<string, SourceSpecification> = {
  [BASEMAP_SOURCE]: {
    type: "vector",
    url: `${OPENFREEMAP}/planet`,
    attribution:
      '<a href="https://openfreemap.org">OpenFreeMap</a> © <a href="https://www.openmaptiles.org">OpenMapTiles</a> © <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>',
  },
  [TERRAIN_SOURCE]: {
    type: "raster-dem",
    tiles: ["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"],
    encoding: "terrarium",
    tileSize: 256,
    maxzoom: 12,
    attribution: '<a href="https://github.com/tilezen/joerd/blob/master/docs/attribution.md">Terrain: Mapzen, AWS Open Data</a>',
  },
  [SATELLITE_SOURCE]: {
    type: "raster",
    tiles: ["https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg"],
    tileSize: 256,
    maxzoom: 13,
    attribution:
      '<a href="https://s2maps.eu">Sentinel-2 cloudless</a> by EOX (contains modified Copernicus Sentinel data 2016)',
  },
};

const line = ["match", ["geometry-type"], ["LineString", "MultiLineString"], true, false];
const name = ["coalesce", ["get", "name:en"], ["get", "name"]];
const roadClass = (...classes: string[]): unknown[] => ["all", line, ["match", ["get", "class"], classes, true, false]];

/** Fills drawn under the sky raster. The satellite layer is hidden until the reader asks for it. */
export const groundLayers = [
  { id: "land", type: "background", paint: { "background-color": c.land } },
  {
    id: "greenspace",
    type: "fill",
    source: BASEMAP_SOURCE,
    "source-layer": "landcover",
    filter: ["match", ["get", "class"], ["wood", "grass"], true, false],
    paint: { "fill-color": c.green, "fill-opacity": ["interpolate", ["linear"], ["zoom"], 4, 0.4, 9, 1] },
  },
  {
    id: "relief",
    type: "hillshade",
    source: TERRAIN_SOURCE,
    paint: {
      "hillshade-shadow-color": c.water,
      "hillshade-highlight-color": c.roadMinor,
      "hillshade-accent-color": c.land,
      "hillshade-exaggeration": ["interpolate", ["linear"], ["zoom"], 3, 0.25, 9, 0.5],
    },
  },
  { id: "water", type: "fill", source: BASEMAP_SOURCE, "source-layer": "water", paint: { "fill-color": c.water } },
  {
    id: SATELLITE_LAYER,
    type: "raster",
    source: SATELLITE_SOURCE,
    layout: { visibility: "none" },
    paint: { "raster-brightness-max": 0.55, "raster-saturation": -0.35 },
  },
] as LayerSpecification[];

const width = (z5: number, z12: number): unknown[] => ["interpolate", ["exponential", 1.4], ["zoom"], 5, z5, 12, z12];
const halo = { "text-halo-color": c.halo, "text-halo-width": 1.4, "text-halo-blur": 0.4 };

/** Linework and labels drawn over the sky raster: thin, quiet, and still legible on its bright end. */
export const overLayers = [
  {
    id: "waterway",
    type: "line",
    source: BASEMAP_SOURCE,
    "source-layer": "waterway",
    minzoom: 8,
    filter: ["match", ["get", "class"], ["river", "canal"], true, false],
    paint: { "line-color": c.labelWater, "line-opacity": 0.25, "line-width": width(0.3, 1.2) },
  },
  {
    id: "rail",
    type: "line",
    source: BASEMAP_SOURCE,
    "source-layer": "transportation",
    minzoom: 9,
    filter: roadClass("rail"),
    paint: { "line-color": c.rail, "line-width": 0.6, "line-dasharray": [4, 3] },
  },
  {
    id: "road-minor",
    type: "line",
    source: BASEMAP_SOURCE,
    "source-layer": "transportation",
    minzoom: 10,
    filter: roadClass("minor", "service", "track"),
    paint: { "line-color": c.roadMinor, "line-width": width(0.2, 0.8) },
  },
  {
    id: "road-major",
    type: "line",
    source: BASEMAP_SOURCE,
    "source-layer": "transportation",
    minzoom: 7,
    filter: roadClass("primary", "secondary", "tertiary"),
    paint: { "line-color": c.roadMajor, "line-width": width(0.3, 1.4) },
  },
  {
    id: "road-motorway",
    type: "line",
    source: BASEMAP_SOURCE,
    "source-layer": "transportation",
    minzoom: 5,
    filter: roadClass("motorway", "trunk"),
    paint: { "line-color": c.motorway, "line-width": width(0.5, 2) },
  },
  {
    id: "boundary-state",
    type: "line",
    source: BASEMAP_SOURCE,
    "source-layer": "boundary",
    minzoom: 4,
    filter: ["all", ["==", ["get", "admin_level"], 4], ["!=", ["get", "maritime"], 1]],
    paint: { "line-color": c.boundary, "line-opacity": 0.45, "line-width": 0.5, "line-dasharray": [3, 2] },
  },
  {
    id: "boundary-country",
    type: "line",
    source: BASEMAP_SOURCE,
    "source-layer": "boundary",
    filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1]],
    paint: { "line-color": c.boundary, "line-opacity": 0.8, "line-width": width(0.6, 1.2) },
  },
  {
    id: "label-water",
    type: "symbol",
    source: BASEMAP_SOURCE,
    "source-layer": "water_name",
    filter: ["match", ["geometry-type"], ["Point", "MultiPoint"], true, false],
    layout: { "text-field": name, "text-font": FONT_ITALIC, "text-size": 12, "text-letter-spacing": 0.08, "text-max-width": 7 },
    paint: { "text-color": c.labelWater, "text-halo-color": c.water, "text-halo-width": 1 },
  },
  {
    id: "label-town",
    type: "symbol",
    source: BASEMAP_SOURCE,
    "source-layer": "place",
    minzoom: 7,
    filter: ["match", ["get", "class"], ["town", "village"], true, false],
    layout: {
      "text-field": name,
      "text-font": FONT,
      "text-size": ["interpolate", ["linear"], ["zoom"], 7, 10.5, 12, 13],
      "symbol-sort-key": ["get", "rank"],
      "text-max-width": 8,
    },
    paint: { "text-color": c.minorLabel, ...halo },
  },
  {
    id: "label-city",
    type: "symbol",
    source: BASEMAP_SOURCE,
    "source-layer": "place",
    minzoom: 3,
    filter: ["all", ["==", ["get", "class"], "city"], ["<=", ["get", "rank"], ["interpolate", ["linear"], ["zoom"], 3, 3, 7, 12]]],
    layout: {
      "text-field": name,
      "text-font": FONT,
      "text-size": ["interpolate", ["linear"], ["zoom"], 3, 10.5, 10, 16],
      "symbol-sort-key": ["get", "rank"],
      "text-max-width": 8,
    },
    paint: { "text-color": c.label, ...halo },
  },
  {
    id: "label-state",
    type: "symbol",
    source: BASEMAP_SOURCE,
    "source-layer": "place",
    minzoom: 5,
    maxzoom: 8,
    filter: ["==", ["get", "class"], "state"],
    layout: { "text-field": name, "text-font": FONT, "text-size": 10.5, "text-transform": "uppercase", "text-letter-spacing": 0.12 },
    paint: { "text-color": c.minorLabel, ...halo },
  },
  {
    id: "label-country",
    type: "symbol",
    source: BASEMAP_SOURCE,
    "source-layer": "place",
    maxzoom: 9,
    filter: ["==", ["get", "class"], "country"],
    layout: {
      "text-field": name,
      "text-font": FONT,
      "text-size": ["interpolate", ["linear"], ["zoom"], 2, 10, 7, 15],
      "text-transform": "uppercase",
      "text-letter-spacing": 0.14,
      "symbol-sort-key": ["get", "rank"],
      "text-max-width": 7,
    },
    paint: { "text-color": c.minorLabel, ...halo },
  },
] as LayerSpecification[];
