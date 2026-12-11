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

<!-- factory:start -->
## Factory

This repo is built by a design-gated factory. Humans approve designs and merge pull requests. Unattended runs build one ticket at a time and give it a first review.

- Approved designs live in `docs/designs/`, indexed by `docs/designs/SITEMAP.md`. A ticket implements one slice of one design and links it.
- EGM artifact directory: docs/designs/drafts
- The gate is `bash .factory/check.sh`.
- Ticket labels: `needs-triage`, `needs-info`, `ready-for-agent`, `agent-in-progress`, `in-review`, `ready-for-human`.

### Brain
Shared context lives in the factory repository's `brain/` (unattended runs get a copy in `.factory-run/brain/`); this project's own is `docs/brain/`.
- Read `brain/FACTS.md`, `brain/PRINCIPLES.md`, `brain/STACK.md` and the playbook for your role before any task, and `docs/brain/DECISIONS.md` and `docs/brain/lessons/` before changing this project. Search the decisions and lessons for the ticket's key terms before you design anything. Unattended runs also get `.factory-run/decisions-current.md` (decisions in force) and `.factory-run/lessons-index.md` (one line per lesson), compiled from these files at the start of the run.
- Never overwrite a brain entry. Add a new dated entry that says what it replaces: `(replaces YYYY-MM-DD)`, plus that entry's opening words when the date has more than one. Replace a shared decision from this project only when the ticket asks for it.
- Always date: entries start with `YYYY-MM-DD`; new lesson files are named `docs/brain/lessons/YYYY-MM-DD-issue-N.md` and start with YAML frontmatter (`date`, `ticket`, `tags`).
- State facts about the owner or the project only if they are in `brain/FACTS.md` or provable from the code. Otherwise leave them out.

### Always
- Write the failing test before the code that makes it pass.
- Run the gate commands and report what they printed before saying anything passes.
- Use the terms in `GLOSSARY.md` for names. Keep changes inside the ticket.

### Ask first
In a session with a person, ask. In an unattended run, write the question to `.factory-run/BLOCKED.md` and stop.
- Adding or upgrading a dependency the design does not name.
- Changing a public interface, a database schema, or a data format.
- Anything the ticket and the design disagree about.

### Never
- Edit `.github/` or `.factory/` from an unattended run.
- Weaken or delete a test, lint rule or type check to get to green.
- Commit credentials, `.env` files, model weights or data files.
- Push to the default branch or merge a pull request.
<!-- factory:end -->
