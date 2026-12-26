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

## Reading night lights

`darkmap.source.read_vnp46a4_tile(path)` reads one tile of NASA Black Marble VNP46A4 (annual composite, HDF5) and returns radiance in nW·cm⁻²·sr⁻¹ with the tile's EPSG:4326 grid.

- Layer: `AllAngle_Composite_Snow_Free` by default; any of the six composites by name.
- Masking: a pixel is NaN (unknown, not dark) if it holds the fill value or a quality code that was not accepted. Fill value, scale factor and offset are read from the dataset's attributes. `accept_quality` defaults to good quality only (`0`); poor (`1`) and gap-filled (`2`) can be added. `accept_land_water` optionally keeps only chosen land/water codes.
- Checks: the tile indices come from the file name (`h20v05` is 20–30°E, 30–40°N); the array size and any coordinates in the file must agree with them. A file that is not VNP46A4 raises `NotVnp46a4Error`.
- The product facts (group path, layer names, fill values, quality codes, tile grid) are constants at the top of `pipeline/src/darkmap/source.py`, each with its source and whether it was verified.

Still missing: the reader has only been run on a small synthetic file written by the tests (`pipeline/tests/synthetic_vnp46a4.py`), never on a real tile, because no Earthdata token has been provided. There is no download, no mosaic of several tiles, no 15″ to 30″ aggregation, no command-line build and no calibration yet, so the map still shows the synthetic fixture.

## Run the checks

```bash
bash .factory/check.sh
```

## Method, in one paragraph

Zenith brightness at a place is the sum of every lit pixel's radiance times its area times a point-spread function of distance. The function comes from a single-scattering integral up the observer's vertical (Garstang 1986): molecules and aerosols, extinction on both paths, the Earth's curvature. It reproduces Walker's measured distance^−2.5 law between 10 and 100 km and falls faster beyond, where the Earth's curve hides the source. The sum is an FFT convolution done in latitude bands, because a degree of longitude is not a fixed distance.

## Credits

Night lights: NASA Black Marble (VNP46A4). Basemap: OpenStreetMap contributors, OpenMapTiles schema, served by OpenFreeMap. Satellite: Sentinel-2 cloudless 2016 by EOX (CC BY 4.0). Terrain: Mapzen terrain tiles on AWS Open Data. Cloud forecast: Open-Meteo. Design system: Cartowolf.
