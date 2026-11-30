# 2026-11-30 — Legacy application retirement

## Overview

**Completed decision:** the user confirmed Airtable migration complete and
authorized removal of all Go implementation. The earlier assessment's conditional
REST-reader reuse proposal is closed: none is worth porting for this application;
no recurring Airtable sync, Python port or Go microservice is planned.

The prior step removed 19 standalone Svelte/Bun frontend files. The subsequent
Go retirement removed 12 source files under `cmd/server`, `cmd/sync-airtable` and
`internal/`, plus root `go.mod`, `go.sum`, Dockerfile, `docker-compose.yml`,
`makefile` and `.vscode/launch.json` (18 files). Both prototypes are absent from
the worktree; **neither cleanup is committed or pushed**. Last published commit
`066d174ecc8fe7f14ae802f78aa908754afb7ad3` still contains both for reference.
This record moves and supersedes `docs/architecture/legacy-go-assessment.md`.

## API / Interfaces

- Historical `cmd/server` built a PostgreSQL pool/router: `/healthz` returned `ok`;
  unauthenticated `GET /api/v1/recipes` listed at most 200 rows, descending ID.
  No UI, detail/write API, search, client pagination, tenant isolation or auth;
  other recipe methods returned 405. `recipes.Recipe` had integer IDs/nullable flat fields.
- `cmd/sync-airtable` read `AIRTABLE_API_KEY`, `AIRTABLE_BASE_ID`, `DATABASE_URL`
  and optional `.env`. `AirtableRecord` held an ID/untyped fields; `ListResponse`
  held records/offset. Authenticated `ListRecords` paged by 100, followed offsets
  and throttled between pages: **pagination existed**.
- Sync required PostgreSQL `public.sync_state`, `airtable_id` and
  `airtable_last_modified`, not Mealie's SQLite/ORM schema. Never run it on current data.
- Mealie's recipe model instead has GUIDs, group/user ownership, structured
  ingredients/instructions, referenced recipes, notes and assets. The Vue client
  uses Mealie `/api/recipes`, CRUD, search and pagination, not `/api/v1/recipes`.

## Data Flow

Historical Go sync: read checkpoint → fetch the entire Airtable `Recipes` table →
individually upsert each recipe → store the maximum last-modified timestamp.
The delta formula was commented out; the checkpoint did not filter requests.
`readCheckpoint` hid **all** query errors as an empty checkpoint, not just a missing row.

Mapping read `Name`, `Instructions`, `Meal`, `Serving Size`, `Prep Time`,
`Cooking Time` and `Last Modified` (`Cooking Time` differed from migrated `Cook Time`).
Numbers were truncated; Ingredient/UOM/RecipeIngredient tables, subrecipes,
notes and attachments were not imported.

The preserved external pre-Git workspace has a stronger Python converter/API
migration and journal. Reported 145 recipes, 902 ingredient lines and 3 subrecipes
are historical evidence, **not fresh counts or a new run**. See
[workspace provenance](../operations/private-state.md): machine-local, not a portable
dependency. This assessment exposes no private contents or images.

## Edge Cases

- SQL upserts committed individually with no run-wide transaction, lock, journal,
  conflict handling or backup; reruns unconditionally overwrote local fields,
  including missing values. Partial failure retained already written rows.
- HTTP 429 had fixed, unbounded retries; error bodies were not closed and request
  construction errors were ignored. The reader was not production-ready.
- The removed prototype had no Go `*_test.go` tests. No Go build/test is needed
  for retired code; this assessment is not runtime or recovery verification.
- Removed root Compose referenced absent `./backend`, development credentials
  and public bindings; removed make targets invoked it and absent migrations.
- `client/`, `server/`, `scripts/` and `deploy/` runtime behavior is unchanged
  (apart from prior deletion-aware `check_secrets.py` handling). Python API,
  backup/state helpers, source guard, sanitized fixtures and licenses are preserved.
- Generic Snyk `.vscode/settings.json`, root `.dockerignore`, current
  `server/docker/Dockerfile`, transitive Svelte/Bun lock dependencies and Caddy's
  unrelated third-party Go binary remain. The Go ignore stanza was removed;
  the Docker context comment is generic. The denied-file test sentinel moved from
  `internal/legacy.go` to `unrelated/legacy.txt`, without weakening exclusions.
- `shared/`, `img/`, branding, dumps/SQL, uploads, exports, backups, local volumes
  and external Python migration journals/provenance are deliberately preserved
  for separate retention/privacy review. Public history is not remediated.
- Validation passed: **181 root tests, 173 passed and 8 skipped**, with the real
  Docker-context boundary test enabled. Development Compose validation and
  whitespace checks passed; the limited pattern scanner reported zero findings
  and separately accounted for all 37 prototype-file deletions. No Go source or
  module files remain in the worktree. Active client/server/deploy and preserved
  data paths match their original committed bytes.
- Owned temporary test directories, context-test image and container were removed.
  No installed service was stopped or existing data volume removed; local/cloud
  runtime state is unchanged. No Go toolchain installation or full app build was
  needed for this source-only retirement.

## Example usage

Edit `client/` using the [developer workflow](../operations/developer-workflow.md).
No legacy sync command is recommended; migration is complete.

## Related files

- Historical paths at `066d174`: `cmd/server/main.go`, `cmd/sync-airtable/main.go`,
  `internal/httpapi/router.go`, `internal/httpapi/recipes/{handler,repo,models}.go`, `go.mod`, `makefile`.
- [Current recipe model](../../server/src/db/models/recipe/recipe.py), [Vue recipe API](../../client/app/lib/api/user/recipes/recipe.ts)
- [Python API helper](../../scripts/mealie_api.py), [state paths](../../scripts/foodie_paths.py), [backup helper](../../scripts/backup_mealie.py)
- [Source layout](../architecture/source-layout.md), [private state and migration provenance](../operations/private-state.md)
