# Foodie

## Overview

Foodie is a recipe and kitchen-management project. Its product direction is a
Foodie-branded, maintained fork of Mealie—not just Mealie behind a new domain.
**The fork is currently an unmodified baseline; application rebranding and product
changes have not been implemented or deployed.** A standalone
[drumstick-and-sparkles identity](branding/README.md) has been approved for integration.

This public repository preserves the original Go 1.24 / Svelte / Bun prototype
alongside the new Mealie source integration. They are separate applications.

| Task | Documentation |
| --- | --- |
| Start here | [Documentation index](docs/index.md) |
| Understand source ownership | [Architecture](docs/architecture/index.md) |
| Run locally, manage state, recover safely | [Operations](docs/operations/index.md) |
| Review rebranding and launch gates | [Plans](docs/plans/index.md) |
| See consolidation provenance | [Changelog](docs/changelog/index.md) |

## Source and application boundaries

- `app/mealie`: submodule of [Noswad123/mealie](https://github.com/Noswad123/mealie),
  forked from [mealie-recipes/mealie](https://github.com/mealie-recipes/mealie).
- `deploy/local/compose.yaml`: local Mealie; `scripts/`: private-state helpers.
- `cmd/`, `internal/`, `frontend/`, root `docker-compose.yml`: legacy prototype.
  Its Compose file contains development credentials and publicly bound ports;
  **do not use it to run Mealie or expose it as a production stack**.

The root checkout pins fork source. Compose currently runs published upstream
Mealie images, not a custom Foodie image. Runtime data lives in Docker volumes;
helper backups, imports, exports and tokens belong outside the checkout.
See [source relationships](docs/architecture/source-layout.md).

The public Mealie fork exists, but the root integration changes are **local,
uncommitted and not pushed to GitHub**. The `foodie` branch exists locally in
`app/mealie`; no changed application source has been published. Legacy code and
Git history remain intact.

## Local use

The prepared local checkout supports the checks below now. **After these
integration changes are committed and published**, a new recursive checkout will
include them (creates local files; requires GitHub SSH access):

```sh
git clone --recurse-submodules git@github.com:Noswad123/foodie.git
cd foodie
```

Until publication, cloning current `origin/main` yields only the legacy app,
not this integration. From the prepared checkout's root, read-only checks:

```sh
docker compose -p foodie -f deploy/local/compose.yaml config --quiet
python3 scripts/build_foodie.py --check
```

Compose validation requires Docker Compose but starts no services. The build
helper defaults to `--check`, validates pinned source without Docker calls, and
does not build. Neither check proves a full Mealie build or cloud deployment.

**Optional local run—mutating:** after reviewing [deployment operations](docs/operations/deployment.md),
this may pull an image, creates/uses `foodie_mealie-data`, and starts Mealie:

```sh
docker compose -p foodie -f deploy/local/compose.yaml up -d mealie
```

Open `http://localhost:9925` on the same computer. Signup is disabled; review
account security before any exposure. This runs upstream Mealie, not a rebrand.

## Safety and private state

- Always select `-p foodie -f deploy/local/compose.yaml` for local Mealie.
  Do not change volume identity or remove volumes as a troubleshooting shortcut.
- Existing tracked database/dump files and PDF/recipe assets in the public
  repository need a separate exposure review. `.gitignore` does not untrack them.
- Foodie's public DNS and trusted HTTPS now respond successfully; application
  rebranding is still deferred. Operational safeguards and browser checks remain
  tracked in the [launch plan](docs/plans/cloud-launch.md). Source integration does
  not automatically push, deploy, or change DNS.
- Keep helper state outside Git; see the [relocation map](docs/operations/private-state.md).

## Future work and licensing

Rebranding and behavior changes belong in the fork. Explicit `--build` requires
at least 4 GiB Docker memory and never pushes or deploys; no build has been run.
See [source/build interfaces](docs/architecture/source-layout.md) and the
[rebranding plan](docs/plans/rebranding.md).

Mealie retains its [AGPL-3.0 license](app/mealie/LICENSE) and upstream notices.
Modified networked versions must provide corresponding source as required by
that license. This does not automatically relicense the legacy Go prototype.
See the [upstream README](app/mealie/README.md) for Mealie documentation.
