# darkmap — design

## Context

New project and repo `Zeevmala/darkmap`: a global web map whose job is to show where the night sky is darkest, for stargazing. Decisions taken with you:

- **Basemap**: a bespoke dark style of our own (new Cartowolf flavor), informed by CARTO Dark Matter, Mapbox Dark, Esri Dark Gray, Stadia Alidade Dark and Protomaps Dark. No third-party raster tiles are blended (licence, and it renders badly).
- **Darkness**: our own skyglow model from VIIRS night lights, validated against the Falchi 2016 atlas and ground SQM readings. Radiance is not sky brightness; the propagation model is the core of the project.
- **v1 features**: darkness layer + legend + point inspection, darkest-site finder, certified dark-sky places, tonight's conditions. English only (Hebrew/RTL not selected).
- **Build**: I create the repo and build in this session. Factory connection (`Add-FactoryRepo.ps1`) stays available later; the repo is laid out for it (`docs/designs/`, `docs/brain/`, `.factory/check.sh`).

Constraints from `factory/brain/STACK.md` and `PRINCIPLES.md`: static-first on GitHub Pages, PMTiles/COG, batch work in Actions, no secrets in the browser, known CRS at every boundary, antimeridian handled and tested, no datasets in git.

## Architecture

```
pipeline/ (Python 3.12, uv, typed)                         web/ (Vite + strict TS, MapLibre GL JS, pmtiles)
VIIRS annual radiance ─▶ skyglow model ─▶ value tiles ──▶  darkness layer (GPU-coloured) + inspect + finder
Wikidata dark-sky places ─▶ FlatGeobuf/GeoJSON ─────────▶  certified places layer
                                                           basemap: Protomaps schema + Cartowolf dark-night flavor
                                                           tonight: astronomy-engine (client) + Open-Meteo clouds
```

### 1. Skyglow model (`pipeline/src/darkmap/`)

Artificial zenith brightness at an observer is the sum of every upward-emitting pixel weighted by how much of its light the atmosphere scatters back down at that distance:

`B_art(x) = c · Σ_s L(s) · A(s) · k(d(x,s))`, then `B_total = B_art + B_natural`, reported in mcd/m², mag/arcsec² and Bortle class.

- `k(d)`: radial point-spread function from a Garstang-type single-scattering integral (Rayleigh + Mie aerosol, Earth curvature, Garstang's upward emission function; see `docs/brain/DECISIONS.md`), integrated numerically once into a lookup table out to ~300 km. `kernel.py`.
- Convolution on the native geographic grid (EPSG:4326, 30″) in **latitude bands**: per band the kernel is rasterised with that band's east-west pixel size (km per pixel shrinks with cos φ), radiance is multiplied by pixel area `A`, bands overlap by the kernel radius, and longitude is padded by wrap-around so the antimeridian is seamless. FFT convolution (`scipy.signal.oaconvolve`). `propagate.py`. This avoids a global reprojection and keeps distance error bounded per band; the band height is chosen so the error is under 1 %, and a test asserts it.
- `c` (and aerosol clarity) fitted against Globe at Night SQM readings with **spatial block cross-validation**; report RMSE in mag/arcsec². Independent check: correlation and bias against the Falchi 2016 atlas (used for validation only, never redistributed — its licence is non-commercial). `calibrate.py`, `validate.py`.
- v1 simplifications, stated in the design doc: sea-level observer, no terrain screening, no snow albedo term, zenith only. These are the v2 path (and where an ML residual correction would later fit).

Input: NASA Black Marble annual composite **VNP46A4** (snow-free, public domain; needs a free Earthdata token, which I will ask for through the secure credential form). The reader sits behind a small source interface so EOG VNL v2.2 can be swapped in. Aurora/fire contamination at high latitude is masked; coverage 75°N–65°S.

Order of work: a regional AOI first (Eastern Mediterranean + one known dark region) to prove model and validation, then global.

### 2. Delivery

- Darkness as **value tiles**, not pre-coloured pictures: mag/arcsec² encoded Terrarium-style into lossless PNG, z0–8, one PMTiles. The browser colours them on the GPU with MapLibre's `color-relief` layer (verify the minimum maplibre-gl version at implementation; fallback is a custom-protocol colouriser). The same tiles answer point inspection and the finder, so map and numbers can never disagree.
- Size budget: ≤ 500 MB for the PMTiles, measured in M2. It is built in Actions, stored as a Release asset, and pulled into the Pages artifact at deploy (never committed). If it exceeds Pages' limits, object storage is added per STACK and recorded in `docs/brain/DECISIONS.md`.
- Basemap tiles: Protomaps schema. Default source is the Protomaps hosted API (free non-commercial, domain-locked publishable key — **you create the key**); until then, development runs on a self-hosted low-zoom extract (z0–6). Hillshade from keyless AWS Terrarium tiles.

### 3. Cartography and Cartowolf changes (branch on `Zeevmala/factory`, for you to merge)

The inversion that drives the design: the subject is the *absence* of light, so the darkest places get the least ink. They must still be findable.

- `tokens/core.tokens.json`: continuous sequential ramp `data.seq.nightsky` (near-black indigo → violet → magenta → amber → pale yellow). One luminance direction, CVD-safe. Deliberately not the rainbow palette of existing light-pollution maps. Nine Bortle stops derived from it.
- `tokens/theme.dark.tokens.json`: third basemap emphasis **`dark-night`** — darker and less chromatic than `dark-muted`, water separated from land by hue rather than lightness, roads as faint hairlines, labels dimmed but ≥ 4.5:1 on both land and the ramp's dark end.
- `lib/adapters.mjs`, `scripts/build.mjs`: emit the new flavor and a continuous-ramp export (CSS gradient + JSON stops). This closes the README's "continuous ramps for rasters: not here yet".
- `test/`: ramp monotonic in lightness, CVD distinguishability of Bortle stops, label/marker contrast over every ramp stop, new flavor measurably less colourful than `dark-muted`.
- `system/project/components/Legend`: continuous-ramp variant with tick labels.
- In darkmap itself: darkness layer under labels; thin isolines at Bortle class boundaries with the ≤ Bortle 2 "dark cores" outlined so pristine sky is a positive mark; subtle hillshade; legend titled "Zenith sky brightness, mag/arcsec²" with Bortle ticks.

### 4. Web app (`web/`)

Vite + strict TypeScript, no UI framework (small surface; Cartowolf components are plain CSS classes). Colours only from tokens; `check-colors.mjs` in the gate.

- **Inspect**: click → decode the value tile → brightness, Bortle class, ratio to natural sky, in a `PlaceCard`.
- **Darkest-site finder**: location + radius → sample z6 value tiles in the geodesic radius → rank darkest pixels with non-maximum suppression → top N with distance and Bortle. Fully client-side. Road-access and drive-time filtering are **not** in v1 (no routing server); distance is geodesic and labelled so.
- **Certified places**: Wikidata (CC0) SPARQL for International Dark Sky Parks/Reserves/Sanctuaries/Communities → points with designation and year; count checked against DarkSky International's published list.
- **Tonight**: `astronomy-engine` for astronomical-darkness window and moon phase/altitude at the selected point; cloud cover from Open-Meteo (keyless).
- Attribution for NASA, OSM/Protomaps, Wikidata, Open-Meteo always visible.

## Milestones

| | Deliverable | Done when |
|---|---|---|
| M0 | Create private repo `Zeevmala/darkmap`, attach it, push scaffold to `main`: `pipeline/`, `web/`, `docs/designs/darkmap.md` (this design), `docs/brain/DECISIONS.md`, `CLAUDE.md`, `.factory/check.sh`, CI workflow | CI green on empty gate |
| M1 | Cartowolf branch on factory: `nightsky` ramp, `dark-night` flavor, continuous legend | `node --test design/test/*.test.mjs` passes |
| M2 | Pipeline: kernel, banded propagation, calibration, validation, tiling — regional AOI, then global | pytest green; validation report committed with real RMSE vs SQM and bias vs Falchi |
| M3 | Map: basemap, darkness layer, isolines, legend, inspect | Playwright screenshots at z2/z6/z9 reviewed |
| M4 | Finder, certified places, tonight | e2e tests pass |
| M5 | Pages deploy workflow, OG tags, accessibility pass | live URL verified (requires you to make the repo public or have Pages on private) |

Work after M0 goes on feature branches with PRs only if you ask for them; otherwise commits land on `main` of the new repo until the site is live, then branch-only.

## Verification

- **Pipeline** (`uv run ruff check . && uv run mypy && uv run pytest`): point source reproduces the analytic kernel; flux conserved across band seams; a source at 179.9°E lights 179.9°W identically; same source at 0° and 60° latitude gives the same brightness at the same ground distance; encode/decode round-trip within 0.01 mag; empty and all-nodata bands handled.
- **Science**: validation report with spatial-CV RMSE against SQM and a difference map against Falchi; spot checks at known sites (Atacama, Mitzpe Ramon, central London) quoted with observed numbers.
- **Design system**: factory design tests.
- **Web**: `tsc`, eslint, `check-colors`, vite build; Playwright (preinstalled Chromium, `--trace off`) for render screenshots, inspect value equals the pipeline raster at fixed coordinates, finder returns the known darkest pixel on a fixture.
- **Live**: after deploy, fetch the site and range-request the PMTiles.
