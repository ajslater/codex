# CLAUDE.md Codex

## Project Overview

Codex is a comic archive web server: Django 6 backend, Vue 3 frontend, SQLite
database, WebSocket status updates. Users browse and read comics (CBZ, CBR, PDF)
through a responsive web UI. A background librarian daemon watches the
filesystem for changes and manages metadata import, cover generation, and search
indexing.

## Hard Rules

@.claude/rules/telemetry-privacy.md — **No personally identifying information,
comic/series/folder/imprint/publisher names, tag values, or admin-flag strings
may ever be collected by or transmitted from `codex/librarian/telemeter/`.**
Telemetry is counts, booleans, and closed-enum keys only. This rule is not
negotiable and not waivable for debugging.

## Commands

<!-- prettier-ignore -->
@~/.claude/rules/devenv.md

### Local Commands

Non exhaustive list of commands specific to this repository

```bash
make install        # Install all dependencies (Python + Node)
make build-frontend # Vite production build
make collectstatic  # Django collectstatic
make build-only     # Build Python wheel (no frontend)
make build-choices  # Generate choices JSON from Django enums
```

## Architecture

### Backend (`/codex/`)

Django app served by Granian (ASGI). Key subsystems:

- **`models/`** — ORM models: Comic, Series, Publisher, Imprint, Library,
  ReadState, Bookmark, ReadingList, Identifier. SQLite with WAL mode.
- **`views/`** — DRF ViewSets organized by feature: `browser/` (comic listings),
  `reader/` (page serving), `admin/` (CRUD), `opds/` (syndication).
- **`urls/`** — API at `/api/v4/`. Sub-routers: `/admin/`, `/auth/`, `/browse/`,
  `/comics/`, `/reader/`, `/reading-lists/`.
- **`serializers/`** — DRF serializers for browser, reader, and admin responses.
- **`librarian/`** — Multiprocessing background daemon with dedicated threads:
    - `CoverThread` — Generate/cache comic covers
    - `ScribeThread` — Metadata import, FTS5 search index sync
    - `LibraryPollerThread` / `LibraryWatcherThread` — Filesystem monitoring
      (polling + inotify)
    - `CronThread` — Scheduled tasks (auto-import, cleanup)
    - `ClerkThread` — Persist user reading positions
    - `NotifierThread` — Broadcast status via WebSockets
- **`websockets/`** — Django Channels consumers. Groups: `ALL` (everyone),
  `ADMIN` (staff). Broadcasts librarian task progress.
- **`settings/`** — Config loaded from `/config/codex.toml` (TOML). Env vars:
  `DEBUG`, `CODEX_CONFIG_DIR`, `TIMEZONE`.
- **`applications/`** — ASGI app layers (HTTP + WebSocket routing, lifespan).
- **`run.py`** — Granian server entry point.

### Frontend (`/frontend/`)

Vue 3 + Vite + Vuetify 4 SPA.

- **Language:** moving from JavaScript to TypeScript 7. New files are `.ts` or
  `<script lang="ts">`; `frontend/legacy-js.js` lists the files not converted
  yet. `src/globals.ts` declares the page's globals.
- **`src/stores/`** — Pinia stores: `browser`, `reader`, `auth`, `metadata`,
  `socket`, `admin`.
- **`src/api/v4/`** — HTTP client (xior) with automatic CSRF token injection.
- **`src/api-schema.ts`** — TypeScript types of the API, generated from the
  OpenAPI schema. Git ignores the file, and `make lint`, `typecheck-frontend`,
  `test-frontend` and `build-frontend` bring it up to date.
  `make build-api-types` only builds it. `frontend/README.md` shows how to use
  it.
- **`src/components/`** — Organized by view: `browser/`, `reader/`, `admin/`,
  `metadata/`, `settings/`.
- **`src/plugins/`** — Vue Router, Vuetify, drag-scroll.
- **Routes:** `/` (home), `/:collection/:parentIds` (browser), `/read/:pk`
  (reader), `/admin` (dashboard).
- **Build output:** Vite builds to `/codex/static_build/`, then `collectstatic`
  copies to `/codex/static/`.

### Docker (`/Dockerfile`)

Multi-stage build with targets:

1. **`builder-base`**: Python 3.15 + Node 26 + build tools
2. **`bun-source`**: only supplies the bun binaries
3. **`codex-ci`**: builder-base + dev deps + full source (used in CI for
   lint/test/build)
4. **`wheel-installer`**: installs the compiled wheel, strips binaries
5. **`final`** (default): minimal production image on
   `ghcr.io/ajslater/python-debian`. Exposes port 9810, volumes `/comics` and
   `/config`.

### CI (`.github/workflows/ci.yml`)

`ci.yml` is devenv's managed copy, like the `devenv-*` workflows and actions and
`bin/ci_config.py` and `bin/docker-release.sh` beside it: `make update-devenv`
copies them in, so edit them in devenv, not here. Codex's settings live in
`pyproject.toml`'s `[tool.devenv.ci]`: `target = "codex-ci"`,
`docker-release = true` and the check matrix Lint, Test Frontend, Test Python
and Build Dist. The jobs run `ci` -> `docker` -> `pypi` and `docker-hub` side by
side -> `release`.

- **`ci`** calls `devenv-check.yml`. Inside it:
    - a gate reads `[tool.devenv.ci]`, runs the Release Preflight on main pushes
      and PRs into main, and on a main push reuses the `python-dist` of an
      earlier run that passed on the same git tree;
    - one image job builds `codex-ci` and pushes it by digest;
    - a fail-fast matrix pulls that image and runs each check's `make` targets;
    - **"CI / Lint, Test & Build Dist"** is the required status check on main.

    `ci`'s outputs (`deploy`, `release`, `version`, `final`, `docker`) are the
    only trigger logic later jobs use.

- **`docker`** (`devenv-docker.yml`) builds the `Dockerfile`'s last stage per
  arch with the build args `VERSION` and `WHEEL` and pushes the ghcr.io
  manifest. **`pypi`** then uploads to PyPI through `devenv-pypi`, and
  **`docker-hub`** (`devenv-docker-hub.yml`, final releases only) mirrors the
  image to the deprecated docker.io repository from `hub.Dockerfile`, with the
  `DOCKER_USER` and `DOCKER_PASS` secrets. **`release`** runs
  `devenv-release.yml` to tag, publish the GitHub Release and merge main into
  develop; its `announce` job posts a final release's NEWS section to the
  Discord webhook in the `DISCORD_RELEASES_WEBHOOK` secret.
- devenv tests the workflows. `tests/test_ci_config.py` guards codex's side: the
  `target` stage, `compose.yaml`'s matching target, and the `VERSION` and
  `WHEEL` build args. CI never runs actionlint, so run `make lint` on macOS
  after editing workflows.

### Makefile Structure

`/Makefile` includes fragments from `/cfg/*.mk`. devenv ships the feature
fragments (`common.mk`, `python.mk`, `django.mk`, `frontend.mk`, `docker.mk`,
`web.mk`, `vue.mk`, `ci.mk`, `api_types.mk`) and `make update-devenv` overwrites
them, so change those in devenv. `codex.mk` is codex's own and holds its
project-specific targets.

`frontend/` has no Makefile. `frontend.mk` runs the scripts of
`frontend/package.json` with bun: `make build-frontend` (which cleans
`codex/static_build/` first), `make clean-frontend`, `make test-frontend` and
`make dev-frontend`.

### Key Libraries

- **Backend:** Django 6, Channels 4.2, DRF 3.16, Granian 3.0, comicbox (comic
  parsing), Pillow, django-cachalot, loguru
- **Frontend:** Vue 3.5, Vite 8, Vuetify 4, Pinia 3, xior
- **Database:** SQLite + WAL + FTS5 full-text search

## Project-Specific Conventions

- Released as both a Python wheel (PyPI) and Docker image (GHCR).
- Config file is TOML (`codex.toml`), not env vars.
- **Browser floor.** `.browserslistrc` is the one declaration of the oldest
  supported browsers, and lint and the Vite build target follow it. Codex owns
  it: `make update-devenv` leaves it alone. The README's Supported Browsers
  section mirrors it, and `tests/test_browser_floor_docs.py` fails until the two
  agree.
- Browser API collects comics by: publisher, series, folder, arc, volume — the
  `collection` URL param selects which.
- Choices/enums are shared between frontend and backend via generated JSON
  (`make build-choices`), each file with its TypeScript types beside it
  (`<name>.d.json.ts`).
- The `compose.yaml` `ci` service mirrors the CI Docker build for local testing.
- **Releases.** Bump the version and add its `## vX.Y.Z[ - Title]` NEWS.md
  section on the develop→main PR; the required check's Release Preflight fails
  without them. After deploy, CI's `release` job runs devenv's
  `bin/release-tag.sh` to tag, publish the GitHub Release from NEWS.md and merge
  main into develop. Finish a failed release with _Re-run failed jobs_ or
  `bin/release-tag.sh` locally (`--dry-run` first). The repo variable
  `RELEASE_AUTOMATION=off` disables both. A positional VERSION only asserts that
  pyproject.toml agrees.
- **Every new librarian job needs a priority.** When adding a `ScribeTask`
  (including any `JanitorTask`), register its class in `_SCRIBE_TASK_PRIORITY`
  (`codex/librarian/scribe/priority.py`) — and, for janitor jobs, in
  `_JANITOR_METHOD_MAP` + `_NIGHTLY_TASKS` (`.../janitor/janitor.py`). A task
  missing from the priority tuple makes `get_task_priority` raise
  `ValueError: tuple.index(x): x not in tuple` when it's queued, so the job
  never runs. `tests/test_scribe_priority.py` guards the janitor subset.

## Linting & Testing

For a quality pass, use the `python-quality-pass` and `js-vue-quality-pass`
skills.

- **Python:** pytest with Django test runner. Results in `test-results/pytest/`.
- **API schema:** `tests/test_api_schema.py` fails on any drf-spectacular error
  or warning. Its `_EXEMPT` is empty: fix a finding where it comes from, never
  list it. `codex/views/schema.py` is codex's `AutoSchema`, and
  `codex/views/admin/json_api_schema.py` that of the JSON:API admin views.
- **API responses:** every `/api/v4/` response a test receives is checked
  against the schema (`tests/api_schema_check.py`), and its test fails on a
  mismatch. `tests/api_schema_exempt.py` could exempt an operation, but it is
  empty and stays so: fix the schema, or the view.
- **Frontend:** vitest. Results in `test-results/`.
- **Lint:** Ruff (Python), ESLint + Prettier (JS/Vue), shellcheck, hadolint
  (Dockerfile). The root `make fix` and `make lint` cover `frontend/`; its only
  ESLint config is the root `eslint.config.js` and its Prettier ignores are in
  the root `.prettierignore`. `make fix-frontend` and `make lint-frontend` do
  the frontend alone.
- **Types:** `make lint` runs `make typecheck-frontend`, which is TypeScript 7's
  `tsc` reading components through the alpha `@vue/content-mapper`. The root
  keeps TypeScript 6, for ESLint only.
- **TypeScript ratchet:** lint rejects a `.js` file or a component without
  `lang="ts"` under `frontend/src` unless `frontend/legacy-js.js` lists it. A
  conversion deletes the file's line; never add one. Run `bunx eslint_d stop`
  after editing the list. `frontend/tests` stays JavaScript for now.
- **Vuetify props:** `frontend/src/vuetify-components.d.ts` makes the type check
  report misspelled props on Vuetify components. When `vuetify-props-check.vue`
  fails after an update, that file needs a look; see `frontend/README.md`.
