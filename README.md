# Foodie

## Overview

Foodie is a recipe and kitchen-management project. Its product direction is a
Foodie-branded, maintained fork of Mealie—not just Mealie behind a new domain.
**Foodie is user-confirmed deployed at https://foodie.jamal-dawson.com.**
Reported public checks verified Foodie branding, SVG wordmark/icon, themes,
manifest and the final corresponding-source archive, not the private VM data audit.
See the [current workflow](docs/operations/developer-workflow.md) and
[original release provenance](docs/operations/identity-rollout.md).

The active application is Vue/Nuxt plus Python/Mealie. Both standalone source
prototypes (Svelte/Bun and Go) have been removed from the worktree. Airtable
migration is user-confirmed complete; no recurring sync, Python port or Go
microservice is planned.

| Task | Documentation |
| --- | --- |
| Start here | [Documentation index](docs/index.md) |
| Understand source ownership | [Architecture](docs/architecture/index.md) |
| Run locally, manage state, recover safely | [Operations](docs/operations/index.md) |
| Develop with HMR, build and promote a release | [Developer workflow](docs/operations/developer-workflow.md) |
| Review CI checks and enable protected manual promotion | [CI/CD operations](docs/operations/ci-cd.md) |
| Review original release and guarded cutover | [Identity rollout](docs/operations/identity-rollout.md) |
| Review rebranding and launch gates | [Plans](docs/plans/index.md) |
| See consolidation provenance | [Changelog](docs/changelog/index.md) |

## Source and application boundaries

- `client/`: active Vue/Nuxt frontend; `server/src/`: active Python backend.
- `server/`: backend tests, dev tooling, Dockerfile, `pyproject.toml` and `uv.lock`.
- `upstream/mealie/`: original notices, docs/configuration and historical provenance;
  its archived `.github` workflows are not active parent CI.
- `deploy/local/compose.yaml`: local Mealie; `scripts/`: private-state helpers.
- Legacy Go source, root Go metadata, Dockerfile, Compose, makefile and Go debug
  launch configuration are retired and removed. Active Docker/Compose tooling
  lives under `deploy/` and `server/docker/`; root `.dockerignore` remains the
  security policy for the full-source build context.

These are ordinary files in one repository, not a submodule. The filesystem name
`server/src` still installs/imports as Python package `mealie`; no mass import
rename is required. Local fallback/cloud bootstrap templates use
upstream images; the installed cloud app has Foodie's identity. Runtime data lives
in Docker volumes; helper backups, imports, exports and tokens belong outside the checkout.
See [source relationships](docs/architecture/source-layout.md).

Source ownership is in this one repository: no separate fork publication or
gitlink update is needed. The identity builder records parent HEAD plus truthful
dirty snapshot metadata. Git history is preserved; neither prototype cleanup is
committed or pushed, and neither changes production. Last published commit
`066d174` still contains both prototypes. See the
[completed retirement decision](docs/changelog/2026-11-30-legacy-app-retirement.md)
for source assessment and retained-data boundaries.

## Local use

An ordinary clone is the checkout model (SSH access required for this URL):

```sh
git clone git@github.com:Noswad123/foodie.git
cd foodie
```

From the checkout root, start the isolated Docker-only HMR stack
(Python 3.11+ and Docker Compose v2; no host Node/pnpm required):

```sh
python3 scripts/dev_foodie.py up
python3 scripts/dev_foodie.py logs
python3 scripts/dev_foodie.py down
```

Open `http://127.0.0.1:3000`; frontend edits belong only in `client/`.
First boot downloads images/dependencies; `down` preserves volumes. Backend is
loopback port 9926 with separate `foodie-dev_mealie-data`, never a production proxy.
Read the [dev stack instructions](deploy/dev/README.md) for the fresh local admin
account and immediately change its password. Never reuse production credentials
or import production data. HMR is not a production/PWA parity check.

Build a release off the VM with `python3 scripts/release_foodie.py build`.
See the [workflow](docs/operations/developer-workflow.md) for checks, SDK-laptop
handoff and explicit production approval. The strict full-source builder
requires a clean parent checkout; uncommitted changes fail that gate.
The upstream port-9925 fallback remains in
[deployment operations](docs/operations/deployment.md).

## Safety and private state

- Use the dev wrapper, or select `-p foodie -f deploy/local/compose.yaml` for
  the separate upstream fallback.
  Do not change volume identity or remove volumes as a troubleshooting shortcut.
- Existing tracked database/dump files and PDF/recipe assets in the public
  repository need a separate exposure review. `.gitignore` does not untrack them.
- Foodie's public identity and trusted HTTPS are confirmed deployed. Remaining
  safeguards and browser checks are tracked in the [launch plan](docs/plans/cloud-launch.md). Source integration does
  not automatically push, deploy, or change DNS.
- Keep helper state outside Git; see the [relocation map](docs/operations/private-state.md).

## Future work and licensing

Branding changes belong in `client/`; the identity release contract rejects backend
drift except the approved manifest patch. The strict full-source
`scripts/build_foodie.py --build` requires at least 4 GiB Docker memory and has not
been run. The separate identity build compiled only the frontend off the VM and
overlaid static assets plus backend manifest metadata onto pinned Mealie 3.31.0.
Database models, auth and recipe behavior are unchanged; this is not a complete
rename of every language or engine internal.
See [source/build interfaces](docs/architecture/source-layout.md) and the
[rebranding plan](docs/plans/rebranding.md).

Mealie retains its [AGPL-3.0 license](upstream/mealie/LICENSE) and upstream notices.
Modified networked versions must provide corresponding source as required by
that license. The deployed UI includes a corresponding-source download and retains
Powered by Mealie, upstream GitHub and sponsor credits. The publicly checked
download is `https://foodie.jamal-dawson.com/foodie-source.tar.gz`. Its README includes
`Foodie Modifications - 2026-11-29`. This does not automatically relicense
the legacy Go prototype.
See the [archived upstream README](upstream/mealie/README.md) for Mealie documentation.
