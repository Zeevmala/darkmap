# Review checklist (darkmap: pipeline + web map)

A violation of any item is a blocking finding, except an item that starts with `(observe)`: the reviewer reports those without blocking, and you remove the mark once the weekly digest shows the item is right when it fires.

## Spatial correctness
- Coordinates are EPSG:4326 longitude, latitude end to end. Any other CRS or axis order is converted at a named boundary, with the source CRS stated, never assumed.
- Distances are great-circle (haversine or geodesic), never Euclidean on degrees. Areas and buffers are never computed in degrees.
- Raster reads respect nodata and masks. Resampling method matches the data: nearest for classes, never bilinear.
- (observe) Property tests: new or changed code that computes on coordinates, geometries or rasters has a Hypothesis (pipeline) or fast-check (web) test for each invariant it is meant to hold, with the input domain stated and the run derandomised.

## Physics and data
- Radiance is not sky brightness. Nothing on the map is coloured from radiance directly; it goes through `darkmap.propagate`.
- Rasters are EPSG:4326, pixel centres, rows north to south. The map and the numbers come from the same value tiles; no pre-coloured tiles.
- A physical constant or formula cites its source in the docstring, and a test checks it against something independent (a closed form, a normalisation, a published law), not against the code's own output.
- Synthetic data is labelled on screen and never deployed.
- No data, tiles, imagery or credentials in git. Pipeline outputs are release assets.
- Every service the web app calls stays keyless. A change that needs an API key or token in the web app is a design decision, not a code change.

## Web
- Colours come from the Cartowolf palette and pass the colour lint (`npm run colors`). No new hard-coded colour.
- Every array handed to the map library is `[lng, lat]`.
- User-supplied or fetched text shown on the map is escaped. No `innerHTML` with unescaped input.
- A new dependency is justified in the commit message and does not duplicate one already installed.
