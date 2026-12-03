# Decisions

Dated, append-only. A new entry says what it replaces.

- 2026-12-01: Frontend is Vite + strict TypeScript with MapLibre GL JS and no UI framework. The interface is a map, a legend, one card and one panel; Cartowolf components are plain CSS classes.
- 2026-12-01: The source's angular emission is Garstang's (1986) function, G = 0.15, F = 0.15, not the three-part function of Falchi et al. (2016) that the first design draft named. Garstang's is published in closed form and its companion aerosol phase function integrates to 1.003 as coded, which checks the transcription. Falchi's weights were fitted to their own calibration data and are to be compared in M2, not assumed.
- 2026-12-01: Double scattering is the first-order factor 1 + τ/3 on each path. It is an approximation; the calibration constant absorbs its mean error, not its dependence on distance.
- 2026-12-01: The natural sky is defined as 22.0 mag/arcsec² (0.171 mcd/m²; Falchi et al. use 0.174) so that no artificial light reads exactly 22.0 and Bortle class 1 means artificial light under 1 % of natural.
- 2026-12-01: Propagation runs on the EPSG:4326 grid in latitude bands, each with one kernel built from exact great-circle distances and pixel areas for the band's middle row. Band height is set so east-west distance error stays under 1 %. No global reprojection.
- 2026-12-02: Night-lights input is NASA Black Marble VNP46A4, which needs an Earthdata token. None has been provided, so no real-data run exists yet. Until one does, the web app is developed against a synthetic fixture that is labelled as such on the map; nothing synthetic is deployed.
- 2026-12-03: Wikidata is not a usable source for certified dark-sky places. Queried 2026-12-03: 39 items are instances of dark-sky preserve (Q3457162) with coordinates, 1 of International Dark Sky Reserve, 16 carry a dark-sky heritage designation; DarkSky International lists about 250 certified places. The layer is not built until a source with a usable licence is chosen. This replaces the Wikidata source named in the design.
- 2026-12-03: The finder accepts only sites on land, tested against the basemap's `earth` polygons at zoom 8. The first version ranked open sea as the darkest place near any coast. Road access is still not checked.
- 2026-12-03: Times in the tonight panel are shown in the reader's time zone, named beside them, not the place's: the app ships no time-zone boundaries.
