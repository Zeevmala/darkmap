import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { PMTiles, Protocol } from "pmtiles";
import "./design/fonts.css";
import "./design/tokens.css";
import "./design/bundle.css";
import "./style.css";
import { skyAt } from "./map/inspect";
import { buildStyle } from "./map/style";
import { renderCard } from "./ui/card";
import { renderLegend } from "./ui/legend";

const absolute = (path: string): string => new URL(path, window.location.href).toString();
const SKY_URL = absolute(import.meta.env.VITE_SKY_URL ?? "fixture/sky.pmtiles");
const BASEMAP_URL = absolute(import.meta.env.VITE_BASEMAP_URL ?? "fixture/basemap.pmtiles");

function element(id: string): HTMLElement {
  const found = document.getElementById(id);
  if (!found) throw new Error(`#${id} is missing from the page`);
  return found;
}

async function start(): Promise<void> {
  maplibregl.setWorkerUrl(workerUrl);
  const protocol = new Protocol();
  maplibregl.addProtocol("pmtiles", protocol.tile);
  const sky = new PMTiles(SKY_URL);
  protocol.add(sky);
  const [header, metadata] = await Promise.all([sky.getHeader(), sky.getMetadata() as Promise<Record<string, unknown>>]);

  const synthetic = metadata.synthetic === true;
  if (synthetic) {
    const notice = element("notice");
    notice.textContent = "Synthetic test data — made-up lights, not a measurement";
    notice.hidden = false;
  }
  renderLegend(element("legend"));

  const map = new maplibregl.Map({
    container: "map",
    style: buildStyle(
      BASEMAP_URL,
      SKY_URL,
      header.maxZoom,
      synthetic ? "Sky brightness: synthetic test data" : "Night lights: NASA Black Marble",
    ),
    center: [header.centerLon, header.centerLat],
    zoom: 5.2,
    maxZoom: 12,
    attributionControl: { compact: false },
  });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
  map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");

  const marker = new maplibregl.Marker({ element: Object.assign(document.createElement("div"), { className: "cw-marker" }) });
  map.on("click", (event) => {
    const { lng, lat } = event.lngLat.wrap();
    marker.setLngLat([lng, lat]).addTo(map);
    skyAt(sky, lng, lat, header.maxZoom)
      .then((mag) => renderCard(element("card"), lng, lat, mag))
      .catch((error: unknown) => {
        console.error(error);
        renderCard(element("card"), lng, lat, null);
      });
  });
  Object.assign(window, { darkmap: map });
}

start().catch((error: unknown) => {
  console.error(error);
  const notice = element("notice");
  notice.textContent = "The map could not load its data.";
  notice.hidden = false;
});
