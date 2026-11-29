# Source layout and fork relationship

## Overview

The root repository is `Noswad123/foodie`, with its original `main` history
preserved at baseline `fd1c0b3`. The Go 1.24.4 backend (`cmd/`, `internal/`) and
Svelte/Bun frontend (`frontend/`) remain legacy prototype code, not the Mealie
backend or frontend. The legacy root Compose configuration also references a
`./backend` build context absent from this checkout; it is not a verified startup path.

The product base is the real GitHub fork
[Noswad123/mealie](https://github.com/Noswad123/mealie), whose parent is
[mealie-recipes/mealie](https://github.com/mealie-recipes/mealie). `app/mealie`
is a Git submodule pinned to full revision
`c87f20d1293b6e7732afe1b25d07ed79152b75a8` (tag `v3.31.0`). The local fork branch
is `foodie`; its upstream remote is `https://github.com/mealie-recipes/mealie.git`.
These branch/remote details describe the prepared checkout, not a guarantee that
every recursive clone creates the same local branch or remotes.

The public fork exists, but the root integration is local, uncommitted and not
pushed to GitHub. The `foodie` branch is local to `app/mealie`, with no modified
source published. Until the root integration is committed and published, cloning
current `origin/main` gets only the legacy app. The prepared checkout already
contains the integration; no legacy source or Git history was removed.

## API / Interfaces

| Boundary | Responsibility |
| --- | --- |
| Root repository | Integration, deployment configuration, helper scripts and docs |
| `app/mealie` fork | Future branding and behavior changes; currently unmodified |
| `.gitmodules` and gitlink | Fork URL and exact source revision used by root checkout |
| Local/cloud Compose | Published upstream images, independent of fork working tree |
| `FOODIE_STATE_DIR` | External private helper state; never a source directory |

`app/upstream.json` declares the fork, upstream, baseline and license provenance.
`scripts/build_foodie.py` defaults to `--check`: it validates an initialized,
clean submodule, HEAD agreement with the root's **indexed** stage-0 gitlink,
baseline ancestry, the declared origin URL, and the presence of the production
Dockerfile and license file. It does not audit license contents or require all
root integration edits to be committed. Check mode makes no Docker calls.

Explicit `--build` runs `app/mealie/docker/Dockerfile` with context `app/mealie`
and target `production`, after the same source checks and Docker capacity check.
It passes `COMMIT=<source revision>` and OCI title (`Foodie`), source (root repo)
and revision labels. The default local image tag is `foodie:source-<12-character
revision>`; `--tag` overrides it. Labels do not implement an application rebrand.

## Data Flow

Root source pin → fork checkout → optional explicit image build → separately
reviewed deployment. Merely changing the fork does not change deployed images.
The upstream Dockerfile builds the Vue frontend and Python backend into a
production image; it does not build the legacy Go/Svelte application.
The real-build guard requires at least 4 GiB of Docker memory: the 1 GiB cloud VM
is not a build host. No build has been run; the helper never pushes or deploys.

## Edge Cases

- Deliberately review upstream merges in the fork, then deliberately update the
  root source pin. Do not treat a moving branch as a reproducible version.
- Preserve AGPL-3.0 licensing, attribution and notices. Provide corresponding
  source for modified network-accessible versions as the license requires.
  Review the legacy application's licensing separately; do not relicense it by assumption.
- A clean source-integration check is not a full Mealie build/test, runtime
  acceptance test or cloud deployment check.
- Source and image digests are different identities. Current Compose images
  remain upstream releases until an explicit image/deployment change is reviewed.

## Example usage

From the prepared local checkout's repository root:

```sh
python3 scripts/build_foodie.py --check
```

This inspects source integration only; it is not an instruction to use
`--build`, publish images, update the submodule or deploy.

## Related files

- [Submodule declaration](../../.gitmodules)
- [Source provenance](../../app/upstream.json) and [build helper](../../scripts/build_foodie.py)
- [Upstream README](../../app/mealie/README.md) and [license](../../app/mealie/LICENSE)
- [Upstream production Dockerfile](../../app/mealie/docker/Dockerfile)
- [Deployment operations](../operations/deployment.md)
- [Rebranding plan](../plans/rebranding.md)
