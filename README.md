# darkmap

A global map of night-sky darkness: where to go to see the stars.

Satellites measure the light that cities send up. What a stargazer cares about is the light the atmosphere sends back down, which spreads for hundreds of kilometres from its source. darkmap models that: it takes annual VIIRS night lights, propagates them through a scattering atmosphere, and maps the resulting zenith sky brightness in mag/arcsec² on a dark basemap built for the purpose.

**Status:** the skyglow model, tiling and web map are written and tested, but only against a synthetic fixture. No real-data run exists yet, the model is uncalibrated, and there is no live site.

- Design: [docs/designs/darkmap.md](docs/designs/darkmap.md)
- Decisions: [docs/brain/DECISIONS.md](docs/brain/DECISIONS.md)

## Layout

```
pipeline/   Python: skyglow model, calibration, tiling
web/        TypeScript + MapLibre GL JS: the map
docs/       design, decisions, lessons
.factory/   the gate script
```

## Run the map locally

```bash
cd pipeline
uv run python scripts/make_fixture.py ../web/public/fixture/sky.pmtiles          # SYNTHETIC lights
cd ../web && npm ci && npm run dev
```

## Run the checks

```bash
bash .factory/check.sh
```

## Method, in one paragraph

Zenith brightness at a place is the sum of every lit pixel's radiance times its area times a point-spread function of distance. The function comes from a single-scattering integral up the observer's vertical (Garstang 1986): molecules and aerosols, extinction on both paths, the Earth's curvature. It reproduces Walker's measured distance^−2.5 law between 10 and 100 km and falls faster beyond, where the Earth's curve hides the source. The sum is an FFT convolution done in latitude bands, because a degree of longitude is not a fixed distance.

## Credits

Night lights: NASA Black Marble (VNP46A4). Basemap: OpenStreetMap contributors, OpenMapTiles schema, served by OpenFreeMap. Satellite: Sentinel-2 cloudless 2016 by EOX (CC BY 4.0). Terrain: Mapzen terrain tiles on AWS Open Data. Cloud forecast: Open-Meteo. Design system: Cartowolf.
