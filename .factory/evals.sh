#!/usr/bin/env bash
# Evals: what "works" means for this project, measured, so the project manager can gate a release
# on numbers instead of impressions. The factory runs the default branch's copy of this file daily
# (pm.yml) on a read-only runner; unattended build runs cannot edit it, so the loop never grades
# itself. Every line records one check into $EVALS_OUT; see the factory's evals/README.md.
#
# Run it yourself:  FACTORY_EVALS=../factory/evals bash .factory/evals.sh && node ../factory/evals/bin/evals-report.mjs
#
# Check ids start with a department: dev, qa, data, geo, design, site, pm.
# --kind regression (default) must keep passing; --kind capability is a target you are climbing.
# Everything here is offline: no Earthdata token, no downloads. Tests marked slow or network are excluded.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
E="$(realpath -m "${FACTORY_EVALS:-$ROOT/../factory/evals}")/bin"
EVALS_OUT="$(realpath -m "${EVALS_OUT:-$ROOT/.factory-run/evals.json}")"
export EVALS_OUT
APP_DIR=web   # the folder that holds package.json
rm -f "$EVALS_OUT"

# ---- pipeline/ (Python): the skyglow model and the tiles it writes ----
cd "$ROOT/pipeline" || { echo "evals: no folder pipeline" >&2; exit 0; }
node "$E/run-check.mjs" --id dev.pipeline-lint -- bash -c "uv run ruff check . && uv run ruff format --check ."
node "$E/run-check.mjs" --id dev.pipeline-types -- uv run mypy

# Spatial invariants the model is tested against: pixel areas sum to the sphere, great-circle distances
# across the antimeridian, propagation equal to a direct sum at any latitude, tiles land on the right place.
node "$E/run-check.mjs" --id geo.grid -- uv run pytest -q -m "not slow and not network" tests/test_grid.py
node "$E/run-check.mjs" --id geo.propagation -- uv run pytest -q -m "not slow and not network" tests/test_propagate.py
node "$E/run-check.mjs" --id geo.tiles -- uv run pytest -q -m "not slow and not network" tests/test_tiles.py
# Physics against independent references: Walker's distance^-2.5 law, the near-source closed form,
# phase functions normalised over the sphere, the published natural-sky luminance.
node "$E/run-check.mjs" --id qa.physics -- uv run pytest -q -m "not slow and not network" tests/test_kernel.py tests/test_photometry.py
# Every offline test, so a new test file is graded even before it gets its own check.
node "$E/run-check.mjs" --id qa.pipeline-tests -- uv run pytest -q -m "not slow and not network"

# The synthetic fixture the web app is developed against: real model, made-up lights. Gitignored, never deployed.
FIXTURE="$ROOT/$APP_DIR/public/fixture/sky.pmtiles"
node "$E/run-check.mjs" --id data.fixture-build -- uv run python scripts/make_fixture.py "$FIXTURE"
if [ -f "$FIXTURE" ]; then
  # Prints: min_lon min_lat max_lon max_lat synthetic name
  read -r f_w f_s f_e f_n f_synth f_name < <(uv run python -c '
import sys
from pmtiles.reader import MmapSource, Reader
with open(sys.argv[1], "rb") as f:
    r = Reader(MmapSource(f))
    h, m = r.header(), r.metadata()
print(h["min_lon_e7"] / 1e7, h["min_lat_e7"] / 1e7, h["max_lon_e7"] / 1e7, h["max_lat_e7"] / 1e7, m.get("synthetic") is True, m.get("name", ""))
' "$FIXTURE" 2>/dev/null)
  # The fixture grid is 24-40°E, 25-38°N (make_fixture.GRID). Swapped lon/lat would read 25,24,38,40.
  if [ "${f_w:-}" = "24.0" ] && [ "${f_s:-}" = "25.0" ] && [ "${f_e:-}" = "40.0" ] && [ "${f_n:-}" = "38.0" ]; then geo_status=pass; else geo_status=fail; fi
  node "$E/record.mjs" --id geo.fixture-extent --status "$geo_status" \
    --threshold "header bounds = 24,25,40,38 (lon,lat; EPSG:4326)" \
    --evidence "PMTiles header of $APP_DIR/public/fixture/sky.pmtiles: ${f_w:-?},${f_s:-?},${f_e:-?},${f_n:-?}"
  if [ "${f_synth:-}" = "True" ] && [[ "${f_name:-}" == *SYNTHETIC* ]]; then lab_status=pass; else lab_status=fail; fi
  node "$E/record.mjs" --id data.fixture-labelled --status "$lab_status" \
    --threshold "metadata synthetic = true and name says SYNTHETIC" --evidence "metadata: synthetic=${f_synth:-?}, name=${f_name:-?}"
else
  node "$E/record.mjs" --id geo.fixture-extent --status fail --evidence "make_fixture.py wrote no $APP_DIR/public/fixture/sky.pmtiles"
  node "$E/record.mjs" --id data.fixture-labelled --status fail --evidence "make_fixture.py wrote no $APP_DIR/public/fixture/sky.pmtiles"
fi

# ---- web/ (TypeScript, MapLibre) ----
cd "$ROOT/$APP_DIR" || { echo "evals: no folder $APP_DIR" >&2; exit 0; }
node "$E/run-check.mjs" --id dev.typecheck -- npm run typecheck
node "$E/run-check.mjs" --id design.colors -- npm run colors
node "$E/run-check.mjs" --id qa.web-tests -- npm test
# Build once; the size budget and the page check read the output (it includes the fixture above).
node "$E/run-check.mjs" --id dev.build -- npm run build

# Every remote host the web app calls is a keyless service credited in the README; a new host fails until credited.
credits="$(sed -n '/^## Credits/,$p' "$ROOT/README.md")"
missing=()
unknown=()
hosts="$(grep -rhoE 'https://[A-Za-z0-9.-]+' src | sed 's#https://##' | sort -u)"
for host in $hosts; do
  case "$host" in
    tiles.openfreemap.org) need=(OpenFreeMap OpenStreetMap) ;;
    tiles.maps.eox.at) need=(EOX) ;;
    s3.amazonaws.com) need=("terrain tiles") ;;
    api.open-meteo.com) need=(Open-Meteo) ;;
    github.com | open-meteo.com | openfreemap.org | openstreetmap.org | www.openmaptiles.org | s2maps.eu) need=() ;; # attribution links
    *) unknown+=("$host"); need=() ;;
  esac
  for term in "${need[@]}"; do grep -qF "$term" <<<"$credits" || missing+=("$term"); done
done
grep -qF "Black Marble" <<<"$credits" || missing+=("NASA Black Marble")
if [ ${#missing[@]} -eq 0 ] && [ ${#unknown[@]} -eq 0 ]; then attr_status=pass; else attr_status=fail; fi
node "$E/record.mjs" --id data.attributions --status "$attr_status" --value "$(( ${#missing[@]} + ${#unknown[@]} ))" \
  --threshold "0 uncredited sources, 0 unknown hosts" \
  --evidence "hosts in $APP_DIR/src: $(echo "$hosts" | tr '\n' ' ')| missing credits: ${missing[*]:-none} | unknown hosts: ${unknown[*]:-none}"

# The target: a build that draws real sky brightness, not the synthetic fixture (no Earthdata token yet, DECISIONS 2026-12-02).
if grep -rqs 'VITE_SKY_URL=' "$ROOT/$APP_DIR"/.env.production "$ROOT/.github/workflows"; then real_status=pass; else real_status=fail; fi
node "$E/record.mjs" --id data.real-sky --kind capability --status "$real_status" \
  --threshold "VITE_SKY_URL points the production build at a non-synthetic archive" \
  --evidence "searched $APP_DIR/.env.production and .github/workflows for VITE_SKY_URL; without it the build reads fixture/sky.pmtiles"

# What a visitor downloads, gzip (MapLibre and its worker are most of it). 503.8 kB on 2026-12-13, plus ~20 %.
[ -d dist ] && node "$E/budget-check.mjs" --id site.bundle-budget --dir dist --ext .js,.css --max-kb 610

# The page draws at phone and desktop size, with no console errors and no serious accessibility violation.
# Vite base "./" so served at /. MapLibre adds its canvas only after the sky archive's header loads.
[ -d dist ] && node "$E/page-check.mjs" --dir dist --base / --prefix design.home --wait-for .maplibregl-canvas

# The owner's scenarios: the app driven with a fixed seed, clock and position (factory evals/DRIVE.md).
# Off-site tiles, TileJSON and the Open-Meteo forecast are answered from .factory/scenarios/fixtures.
[ -d dist ] && [ -d "$ROOT/.factory/scenarios" ] && node "$E/drive.mjs" --dir dist --base / --scenarios "$ROOT/.factory/scenarios" --repeat 2

exit 0
