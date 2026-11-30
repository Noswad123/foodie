# Single-repository source layout

## Overview

Foodie now owns ordinary `client/`, `server/` and `upstream/mealie/` files in
`Noswad123/foodie`. The source-layout migration and fixture safety fix were
published at `066d174`; the earlier integration commit `2a8e691` (`incorporate
mealie`) remains history. Neither prototype cleanup is committed or pushed;
`066d174` still contains the prior Go/Svelte application.
Separate fork publication and parent gitlink updates are no longer prerequisites.

The imported baseline is Mealie `v3.31.0`, commit
`c87f20d1293b6e7732afe1b25d07ed79152b75a8`, originally integrated through
[Noswad123/mealie](https://github.com/Noswad123/mealie) from
[mealie-recipes/mealie](https://github.com/mealie-recipes/mealie). Those identities
are historical provenance, not a current gitlink. The standalone root Svelte/Bun
frontend was removed (19 tracked files, including `bun.lockb`), along with its
obsolete ignore section. The user then confirmed Airtable migration complete and
authorized removal of all Go implementation: 12 Go source files under `cmd/` and
`internal/`, root `go.mod`/`go.sum`, `makefile`, Dockerfile, `docker-compose.yml`
and `.vscode/launch.json` (18 files). Generic `.vscode/settings.json` is retained.
Git history is preserved. See the [completed retirement record](../changelog/2026-11-30-legacy-app-retirement.md);
no recurring Airtable sync, Python port or Go microservice is planned.

## API / Interfaces

| Path / interface | Current responsibility |
| --- | --- |
| `client/` | Active Vue/Nuxt frontend, tests, lockfile and `public/` assets |
| `server/src/` | Backend source and packaged resources; Python namespace remains `mealie` |
| `server/tests/`, `server/dev/`, `server/docker/` | Backend fixtures/tests, development tools and production image recipe |
| `server/pyproject.toml`, `server/uv.lock` | Distribution metadata, package mapping and unchanged dependencies |
| `upstream/mealie/` | Original README, AGENTS, license/notices, docs, configs and archived `.github`; reference only, not active parent CI |
| `upstream/mealie/provenance.json` | Former `app/upstream.json`: origin/baseline and known identity-release hashes |
| `upstream/mealie/backend-baseline.json` | Immutable upstream inventory of 639 backend files (Git blob IDs), including assets |
| `upstream/mealie/test-fixtures.json` | Pinned 47-file canonical fixture inventory, including 18 ZIPs |
| `upstream/mealie/sanitized-fixtures.json` | Separately pinned credential-removal overrides for exactly two HTML fixtures |
| `scripts/source_contract.py` | Portable source-integrity guard; no `.git/modules` runtime dependency |
| `FOODIE_STATE_DIR` | External private helper state; never corresponding source |

### Filesystem versus Python namespace

`server/pyproject.toml` uses setuptools automatic discovery with
`[tool.setuptools] package-dir = {mealie = "src"}` and package data enabled.
There is no `packages.find` override. The distribution stays `mealie` 3.31.0;
imports, the `mealie.main:main` console entry point and installed resources remain
under `mealie/`. Moving the physical directory does **not** rename hundreds of
Python imports. Editable installation maps `import mealie` to `server/src`.
Image targets such as `/opt/mealie/lib/python3.14/site-packages/mealie/` therefore
remain correct even though host source paths changed.

`validate_source(root, files=None)` checks provenance, the pinned inventory's own
SHA-256, ordinary directories/files and the exact backend file set/blob IDs.
Only `routes/spa/manifest.py` may differ, and it must still exist. Missing, added,
modified non-manifest files (including assets) and backend symlinks are rejected;
interpreter cache artifacts are excluded. `uv.lock` must match its original blob;
the TOML `project` and `dependency-groups` must remain semantically unchanged,
including name/version/dependencies. The package mapping is checked separately.
This is not a backend/dependency-upgrade pipeline.

## Data Flow

Host `client/` edits → read-only binds under dev Docker workdir `/client` → HMR
on loopback 3000 → isolated local API on 9926 and `foodie-dev_mealie-data`.
Seeded unit locales come from `server/src/repos/seed/resources/units/locales`;
42 client locale imports changed mechanically without translation-text changes.
The asset/source generator targets `client/public/`. Dev uses the pinned backend
image plus the manifest overlay, not live execution of all host backend edits.

The identity builder snapshots filtered tracked **and untracked, non-ignored**
`client/`, `server/` and `upstream/mealie/` preferred source plus explicit build,
branding and license inputs. It validates the distributed bytes as well as the
live source. Archives exclude databases, secrets, Git metadata and caches;
canonical test fixtures are source, not private runtime backups. Their pinned
inventory validates all 47 approved files before inclusion, including files that
Git ignores. The original inventory remains unchanged; a separately pinned
sanitization manifest records the upstream and approved replacement blob IDs for
exactly two HTML pages. Their full Recipe JSON-LD is preserved while unrelated
credential-bearing page configuration is removed. Noncanonical files in
`server/tests/data/` are excluded. Application
source directories named `data`, including all nine Data Management pages, remain
included; runtime exclusions must not remove real routes.
Metadata records parent HEAD and dirty state, not an invented migration commit.
The snapshot is hashed, frontend tests/type comparison run off-VM, and compiled
assets plus manifest metadata are overlaid onto the pinned official Mealie image.
Backend models, auth and recipe behavior remain unchanged. The archive includes
rebuild instructions, lockfiles, notices and build configuration; retain AGPL-3.0
attribution, Powered by Mealie and upstream GitHub/sponsor credits.

Type comparison uses the **original** upstream `frontend` and seeded locales at
the exact baseline, not a migrated/modified surrogate. The builder fetches that
public commit into a retained single-commit bare disk cache on first use (or
cache mismatch), verifies it and then archives it. Checked disk-backed cache/run
storage and run-local `TMPDIR` are used. A valid cache avoids a fetch; do not
assume a first build is offline. The successful initial public fetch is recorded
in the [migration evidence](../changelog/2026-11-29-source-layout.md).

The strict `build_foodie.py --check` instead requires a clean parent Git checkout,
tracked ordinary client/backend source (no gitlinks), and the portable contract.
It makes no Docker calls. Explicit `--build` uses repository-root context,
`server/docker/Dockerfile`, target `production`, parent commit labels and default
tag `foodie:source-<12-character parent revision>`. It requires at least 4 GiB
Docker memory, never pushes/deploys, and rejects uncommitted parent changes.
The full production image build was not run for the source-layout migration.
Root `.dockerignore` restricts this context to client, backend source/metadata,
Docker helpers and the upstream license, excluding local environment files,
Git, private state and generated dependencies. This works with legacy Docker as
well as BuildKit; a Dockerfile-specific ignore alone is insufficient for legacy
builders. The deliberate `client/public/foodie-source.tar.gz` input is retained.
The [release workflow](../operations/developer-workflow.md) retains build-once,
manual promotion and guarded rollback; compilation does not belong on the 1 GiB VM.

## Edge Cases

- `.gitmodules` and the nested `app/mealie/.git` pointer were removed. Historical
  objects in `.git/modules/mealie` were retained, with no Git-config change;
  they are not required to validate source, clone, build or run the application.
- No active root mise setup exists. The upstream mise configuration is archived
  reference material only, like upstream CI/configuration generally.
- No root makefile, Dockerfile or Compose remains. Active Docker/Compose configs
  are under `deploy/` and `server/docker/`; root `.dockerignore` remains intact.
  Caddy's third-party Go binary is unrelated to the retired implementation.
- No local legacy frontend `node_modules`, private `.env` or build caches were
  found or removed. Transitive Svelte/Bun references in `client/pnpm-lock.yaml`
  remain untouched: they are not a standalone application. The active Vue client
  and Python backend were not removed or changed by this cleanup.
- All 18 canonical backend fixture ZIPs were preserved; explicit
  `server/.gitignore` exceptions make them trackable. Private ZIPs remain excluded.
  `shared/`, `img/`, branding assets, dumps/SQL, uploads, exports, backups, local
  volumes and external Python migration journals/provenance are deliberately
  preserved. Their separate retention/privacy review remains unresolved;
  source retirement does not remediate public history.
- Full-source cleanliness is not a snapshot build requirement; conversely a
  successful snapshot does not establish clean Git, a full backend build or cloud
  acceptance. Typecheck debt remains: complete-tree validation currently reports
  285/285 with zero new diagnostics; earlier incomplete 282/282 runs are not the
  current acceptance evidence.
- Prior release hashes identify the original built artifact, not newly relocated
  bytes. Preserve [original release identity](../operations/identity-rollout.md#release-identity)
  and [dated migration evidence](../changelog/2026-11-29-source-layout.md) separately.

## Example usage

From the checkout root, inspect strict source eligibility without Docker:

```sh
python3 scripts/build_foodie.py --check
```

Expect rejection if the parent worktree has uncommitted changes. For ordinary UI
development use `python3 scripts/dev_foodie.py up`; the legacy root makefile has
been removed.

Optional native backend setup, from `server/`, requires compatible Python 3.14,
uv, system libraries, dependencies and isolated disposable state:

```sh
uv sync --locked
uv run mealie
```

These install dependencies/start an app, not read-only checks. Native uv execution
was not tested for this migration; do not use `python src/app.py` or production
data. Do not collect backend pytest casually: imports/fixtures can mutate a DB.

## Related files

- [Provenance](../../upstream/mealie/provenance.json), [backend inventory](../../upstream/mealie/backend-baseline.json)
- [Portable contract](../../scripts/source_contract.py), [contract tests](../../tests/test_source_contract.py)
- [Python package configuration](../../server/pyproject.toml), [lockfile](../../server/uv.lock)
- [Archived upstream README](../../upstream/mealie/README.md), [license](../../upstream/mealie/LICENSE)
- [Full-source builder](../../scripts/build_foodie.py), [production Dockerfile](../../server/docker/Dockerfile)
- [Docker context policy](../../.dockerignore), [fixture inventory](../../upstream/mealie/test-fixtures.json)
- [Identity builder](../../scripts/build_identity_release.py), [asset generator](../../scripts/generate_identity_assets.py), [packager](../../scripts/package_identity_release.py)
- [Dev Compose](../../deploy/dev/compose.json), [developer workflow](../operations/developer-workflow.md)
- [Private state](../operations/private-state.md), [rebranding plan](../plans/rebranding.md)
