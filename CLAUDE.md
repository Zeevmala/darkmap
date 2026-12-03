# darkmap

A global web map of night-sky darkness for stargazing. `pipeline/` (Python) turns satellite night lights into zenith sky brightness with a skyglow model and writes value tiles; `web/` (TypeScript, MapLibre) draws them on a bespoke dark basemap. The design is `docs/designs/darkmap.md`; decisions are in `docs/brain/DECISIONS.md`. Read both before changing anything.

## Commands

```bash
bash .factory/check.sh                                              # the gate: everything below
cd pipeline && uv run ruff check . && uv run mypy && uv run pytest  # model
cd web && npm run check                                             # typecheck, lint, colour lint, build
```

## Invariants

- Radiance is not sky brightness. Nothing on the map is coloured from radiance directly; it goes through `darkmap.propagate`.
- Every raster is EPSG:4326, pixel centres, rows north to south. Distances are great-circle on the sphere in `darkmap.atmosphere.EARTH_RADIUS_KM`. Never measure in degrees.
- The map and the numbers come from the same value tiles. Do not add pre-coloured tiles.
- Colours come from Cartowolf tokens (`web/src/design/`, copied from `Zeevmala/factory/design/dist`). No hand-written colours; the colour lint enforces it.
- No API keys or tokens in the web app: every service it calls is keyless (OpenFreeMap, EOX, AWS terrain tiles, Open-Meteo).
- No data, tiles or credentials in git. Pipeline outputs are release assets.
- Synthetic data is always labelled on screen and never deployed.
- A physical constant or formula cites its source in the docstring. A test checks it against something independent (a closed form, a normalisation, a published law), not against the code's own output.
