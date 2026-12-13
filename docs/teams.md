# Teams

Who owns what in this repository. Department ids match the check prefixes in `.factory/evals.sh`
and the release gate in the factory's `brain/playbooks/pm.md`.

| Department | Id | Owns | Release gate items | Where it shows |
|---|---|---|---|---|
| **Project management** | `pm` | The milestone, the release gate, the critical path, the owner's questions | All; signs off release | "Road to production" issue (`pm-report`), `.claude/agents/project-manager.md`, `docs/designs/SITEMAP.md` |
| Development | `dev` | Code, build, tests: `pipeline/src/darkmap/`, `web/src/` | Gate, CI | `.factory/check.sh`, `.github/workflows/ci.yml`, `dev.*` evals |
| QA | `qa` | Acceptance criteria, regression tests, the review checklist | Regression evals, review queue | `.factory/review-checklist.md`, `pipeline/tests/`, `web/tests/`, `qa.*` evals |
| Data | `data` | Night-lights source, the synthetic fixture, credits, rebuild scripts | Data provenance | `data.*` evals, `pipeline/scripts/make_fixture.py`, README "Credits", `docs/brain/DECISIONS.md` |
| Spatial | `geo` | EPSG:4326 grids, great-circle distances, latitude bands, tile placement | Spatial | `geo.*` evals, `pipeline/src/darkmap/grid.py`, `propagate.py`, `tiles.py` |
| Design | `design` | The map and the interface: Cartowolf tokens, colour lint, accessibility, phone and desktop layout | Design | `design.*` evals and screenshots, `web/src/design/`, `docs/designs/darkmap.md` |
| Platform | `site` | Hosting, HTTPS, headers, size budget, uptime (no live site yet) | Live | `site.*` evals, `web/vite.config.ts` |

The project manager does not build. It reads every department's evidence once a day, keeps the
"Road to production" issue current and asks the owner only what the owner alone can decide.
