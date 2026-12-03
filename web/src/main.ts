import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { PMTiles, Protocol } from "pmtiles";
import "./design/fonts.css";
import "./design/tokens.css";
import "./design/bundle.css";
import "./style.css";
import { type Site, findDarkest } from "./map/finder";
import { skyAt } from "./map/inspect";
import { LandMask } from "./map/land";
import { OPENFREEMAP, SATELLITE_LAYER } from "./map/basemap";
import { SKY_LAYER, buildStyle } from "./map/style";
import { cloudCover, tonight } from "./sky/tonight";
import { renderCard, renderSites, renderTonight } from "./ui/card";
import { renderLegend } from "./ui/legend";

const absolute = (path: string): string => new URL(path, window.location.href).toString();
const SKY_URL = absolute(import.meta.env.VITE_SKY_URL ?? "fixture/sky.pmtiles");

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

  const satellite = element("satellite");
  satellite.addEventListener("click", () => {
    const on = satellite.getAttribute("aria-pressed") !== "true";
    satellite.setAttribute("aria-pressed", String(on));
    map.setLayoutProperty(SATELLITE_LAYER, "visibility", on ? "visible" : "none");
    map.setPaintProperty(SKY_LAYER, "color-relief-opacity", on ? 0.6 : 1);
  });

  const marker = new maplibregl.Marker({ element: Object.assign(document.createElement("div"), { className: "cw-marker" }) });
  const finderZoom = Math.min(6, header.maxZoom);
  const tileJson = (await (await fetch(`${OPENFREEMAP}/planet`)).json()) as { tiles: string[] };
  const land = new LandMask(tileJson.tiles[0] as string, 8);
  let origin = { lng: 0, lat: 0 };
  let sites: Site[] = [];
  let siteMarkers: maplibregl.Marker[] = [];
  const clearSites = (): void => {
    siteMarkers.forEach((siteMarker) => siteMarker.remove());
    siteMarkers = [];
    sites = [];
  };
  const card = element("card");
  card.addEventListener("submit", (event) => {
    event.preventDefault();
    const radiusKm = Number(new FormData(event.target as HTMLFormElement).get("radius"));
    const results = element("finder-results");
    results.innerHTML = `<li class="dm-finder__empty">Searching…</li>`;
    findDarkest(sky, land, origin, radiusKm, finderZoom)
      .then((found) => {
        clearSites();
        sites = found;
        renderSites(results, sites, radiusKm);
        siteMarkers = sites.map((site, i) =>
          new maplibregl.Marker({
            element: Object.assign(document.createElement("div"), { className: "dm-site-marker", textContent: String(i + 1) }),
          })
            .setLngLat([site.lng, site.lat])
            .addTo(map),
        );
        if (sites.length > 0) {
          const bounds = new maplibregl.LngLatBounds([origin.lng, origin.lat], [origin.lng, origin.lat]);
          sites.forEach((site) => bounds.extend([site.lng, site.lat]));
          map.fitBounds(bounds, { padding: { top: 80, bottom: 80, left: 340, right: 80 }, maxZoom: 9 });
        }
      })
      .catch((error: unknown) => {
        console.error(error);
        results.innerHTML = `<li class="dm-finder__empty">The search could not read the map data.</li>`;
      });
  });
  card.addEventListener("click", (event) => {
    const button = (event.target as HTMLElement).closest<HTMLElement>("[data-site]");
    const site = button ? sites[Number(button.dataset.site)] : undefined;
    if (site) map.flyTo({ center: [site.lng, site.lat], zoom: 9 });
  });

  map.on("click", (event) => {
    const { lng, lat } = event.lngLat.wrap();
    origin = { lng, lat };
    clearSites();
    marker.setLngLat([lng, lat]).addTo(map);
    const showTonight = (): void => {
      const night = tonight(new Date(), lat, lng);
      const stillHere = (): boolean => origin.lng === lng && origin.lat === lat;
      renderTonight(element("tonight"), night, undefined);
      if (!night.dark) return;
      cloudCover(lat, lng, night.dark.start, night.dark.end)
        .then((cloud) => stillHere() && renderTonight(element("tonight"), night, cloud))
        .catch((error: unknown) => {
          console.error(error);
          if (stillHere()) renderTonight(element("tonight"), night, "failed");
        });
    };
    skyAt(sky, lng, lat, header.maxZoom)
      .catch((error: unknown) => {
        console.error(error);
        return null;
      })
      .then((mag) => {
        renderCard(card, lng, lat, mag);
        showTonight();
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
