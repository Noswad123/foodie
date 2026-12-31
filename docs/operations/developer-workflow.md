# Developer and release workflow

## Overview

Foodie is user-confirmed deployed at https://foodie.jamal-dawson.com. Reported
public checks verified `brandingName: Foodie`, SVG wordmark/icon, themes, manifest
and corresponding-source SHA-256
`94646445f5cf8f1e2f66fcdac3decdee34b368617d874590a13ae4dac98090fe`.
This is public identity/source evidence, **not private VM receipt/data-audit proof**.
The [original first-release record](identity-rollout.md#release-identity) and
[historical validation](../changelog/2026-11-29-identity-release.md) are unchanged.

Develop the frontend only in `client/`; the legacy root Svelte/Bun app was removed.
Backend source is physically
`server/src/` but still installs/imports as Python package `mealie`. These are
ordinary parent-repository files; no submodule checkout is needed. The completed
source-layout migration and fixture safety fix were published at `066d174`.
Separate fork publication/gitlink updates are obsolete. Both legacy Go and
Svelte/Bun source prototypes are now removed from the worktree, but neither
cleanup is committed or pushed; published `066d174` still contains both.
See the [source contract](../architecture/source-layout.md) for provenance,
packaging and archived upstream configuration boundaries. Workflow approval does
not authorize production deployment or agent Git writes. No production commands
were executed in this documentation session.

## API / Interfaces

Run examples from the prepared repository root unless noted. Python helpers use
the standard library and Python 3.11+; local development requires Docker Engine/Compose v2, not
host Node or pnpm.

| Command | Effect |
| --- | --- |
| `python3 scripts/dev_foodie.py check` | Validate fixed dev Compose configuration; no services started |
| `python3 scripts/dev_foodie.py up` | Start isolated HMR/backend; may download images and dependencies |
| `python3 scripts/dev_foodie.py logs` | Follow bounded service logs |
| `python3 scripts/dev_foodie.py down` | Remove dev containers/network, never volumes |
| `python3 scripts/dev_foodie.py test` / `lint` | One-shot all frontend Vitest / lint; run with stack down |
| `python3 scripts/release_foodie.py build` | Compile/test frontend on Docker workstation, build identity image and package handoff |
| `python3 scripts/release_foodie.py package /absolute/path/to/identity-<20hex>` | Package an existing successful build after inventory validation; no compilation |
| `python3 scripts/release_foodie.py deploy --archive PATH --sha256 HASH` | Upload, checksum-check, privately extract and run read-only VM preflight; no app cutover |
| `python3 scripts/release_foodie.py status --unit foodie-identity-<32hex>` | Read the reported rollout service journal via gcloud/IAP |

## Data Flow

### Isolated development

The `foodie-dev` project serves HMR at `http://127.0.0.1:3000`, backend at
`http://127.0.0.1:9926`, and uses `foodie-dev_mealie-data`. These are separate
from the upstream fallback on 9925 and its `foodie_mealie-data` volume. Both API
variables point at the local backend, never a production proxy. Signup is disabled.

First boot installs pinned pnpm 12.18.0 and frozen-lockfile dependencies under
pinned Node 26 in Docker volumes. Wait for Nuxt readiness in `logs`; detached
`up` returning is not readiness. Source binds are read-only to containers; edit
on the host. Read the [dev README](../../deploy/dev/README.md#fresh-local-admin)
for the fresh-volume upstream default local admin and immediately change its email
and password. Use disposable data/credentials only; never reuse production
credentials or import production data by default.

Docker frontend workdir is `/client`; seeded unit locales bind under
`/server/src/repos/seed/resources/units/locales`. Generated public assets/source
downloads belong under `client/public/`. The backend runs the pinned image plus
the host manifest patch, not every host backend edit. Installed image paths retain
`site-packages/mealie/`: filesystem relocation is not a Python namespace rename.
No active root mise setup exists; the legacy root makefile, Dockerfile and Compose
have been removed. Use the active tooling under `deploy/` and `server/docker/`.

### Build once, package and promote

`release_foodie.py build` calls the identity builder then packager. On a Docker
workstation it snapshots preferred source, runs **all frontend Vitest**, compares
type diagnostics against the pinned baseline, generates static assets and
assembles a copy-only identity image over unchanged Mealie 3.31.0 backend behavior
(except approved manifest metadata). **Never compile frontend on the VM.**

The typecheck gate rejects new/increased diagnostics; it does not claim a clean
typecheck. The original 282/282 comparison remains historical, not a guaranteed
count for future builds. Review each build's `typecheck-comparison.json` and
`manifest.json`. Identity versions are content-addressed `identity-<20hex>`, not
backend version bumps. Source metadata records HEAD, dirty state and modification
date, using the parent commit and truthful dirty snapshot state.
This is not a backend/database-migration or dependency-upgrade pipeline.

The source archive includes filtered tracked and untracked, non-ignored files in
`client/`, `server/` and `upstream/mealie/`, plus explicit build inputs; databases,
secrets, Git metadata and caches are excluded. New frontend files need not be
staged merely to enter a snapshot. The portable 639-file backend inventory rejects
missing/added/modified backend source or assets except the manifest patch; the
lockfile and project/dependency groups remain fixed. The strict full-source builder
separately requires a reviewed clean **parent** checkout and rejects uncommitted
changes. This documentation authorizes no staging, commits or pushes.

Typecheck comparison reads the original exact upstream baseline through a retained
single-commit disk cache, not `.git/modules/mealie`. First use/cache mismatch
fetches the public commit; a verified cached baseline needs no fetch. Cache/run
space is checked and subprocess `TMPDIR` is disk-backed. Migration validation
does not establish that a cold network fetch was actually exercised.

Builds require the cached pinned Mealie base, public npm access, Docker capacity
for the 4 GiB build container and verified disk-backed storage with at least
8 GiB free in checked build locations. Outputs live under
`${FOODIE_STATE_DIR:-$HOME/.local/share/foodie/state}/releases`; run-local build
trees are cleaned, shared caches retained. Review any reported cleanup failure.
The packager prints JSON with `archive`, `sha256`, `bytes`, `release_id`, and
`image`. Retain that trusted result; the **outer handoff SHA** is not the source
archive hash or image ID. Existing release/archive paths are not overwritten.

## Example usage

### Daily UI loop

These commands mutate only local Docker state; no release or cloud access:

```sh
python3 scripts/dev_foodie.py up
python3 scripts/dev_foodie.py logs
python3 scripts/dev_foodie.py down
python3 scripts/dev_foodie.py test
python3 scripts/dev_foodie.py lint
```

Run checks with the stack down to avoid racing shared dependency/generated
volumes. Data and caches intentionally survive `down`; monitor disk use. See the
[dev storage guidance](../../deploy/dev/README.md#isolation-and-storage).

When Docker runs on Bumblebee, run this on the browser laptop and open localhost
port 3000; do not publicly bind the dev stack:

```sh
ssh -N -L3000:127.0.0.1:3000 jdawson@bumblebee.local
```

Docker Desktop on Mac may deliver bind-mount watch events differently; if HMR
misses edits, check file sharing/watch behavior and container logs rather than
changing production settings. The Bumblebee tunnel is an alternative.

### Workstation build and SDK-laptop handoff

On the Docker build workstation:

```sh
python3 scripts/release_foodie.py build
```

To package an existing valid build instead, use the `package` command in the
interface table. Preserve the resulting archive and trusted SHA; do not regenerate
an old release and assume the historical hash still applies.

Bumblebee lacks `gcloud`; deploy from the laptop with the installed, authenticated
Google Cloud SDK. The deploy/status paths are standalone stdlib: copy **only**
`scripts/release_foodie.py` and the built archive, not the whole checkout or any
private backup/state directories. For example, on the laptop (replace the release
placeholder with the actual packaging result):

```sh
scp jdawson@bumblebee.local:/home/jdawson/Projects/foodie/scripts/release_foodie.py ~/Downloads/
scp jdawson@bumblebee.local:/home/jdawson/.local/share/foodie/state/releases/foodie-identity-<20hex>.tar.gz ~/Downloads/
```

If using the copied helper, run from `~/Downloads` and substitute
`python3 release_foodie.py` for `python3 scripts/release_foodie.py` below.
Placeholders are descriptive, not literal shell operands.

### Preflight, then separately approved apply

The following contacts the real VM (`jamallin / us-east1-b / foodie`) via IAP,
uploads/extracts private files and performs runtime preflight, but **does not
cut over the app**:

```sh
python3 scripts/release_foodie.py deploy \
  --archive /absolute/path/foodie-identity-<20hex>.tar.gz \
  --sha256 <trusted64hex>
```

Use the actual 64-character lowercase handoff hash from trusted packaging output.
Only after successful preflight, explicit production approval, a **fresh backup
downloaded from the current cloud app to another computer**, and pausing recipe/
settings edits, rerun with both safeguards:

```sh
python3 scripts/release_foodie.py deploy \
  --archive /absolute/path/foodie-identity-<20hex>.tar.gz \
  --sha256 <trusted64hex> --apply --confirm-off-vm-backup
```

The helper reuploads, verifies and privately extracts the payload, preflights,
then uses `systemd-run --wait` for the guarded rollout. It persists through SSH
disconnects. **Retain the printed planned/service unit name**. If disconnected
or interrupted, inspect it before doing anything else; never blindly retry:

```sh
python3 scripts/release_foodie.py status --unit foodie-identity-<32hex>
```

Review journal outcome and the [guarded rollout checks](identity-rollout.md#data-flow),
including private audit/receipt acceptance and browser/PWA checks. Do not publish
private configs, receipts, credentials or user data.

### Check source before publishing

Before committing or pushing imported fixtures, run the redacted local check:

```sh
python3 scripts/check_secrets.py
```

After committing, inspect the actual outgoing tree as well:

```sh
python3 scripts/check_secrets.py --revision HEAD
```

This bounded offline scanner reports paths, rules and line numbers, never matched
values. It covers selected AWS/GitHub patterns, not GitHub's full detection engine
or credential activity. Keep push protection enabled. If a rejected unpublished
commit contains credentials, a later cleanup commit does not remove that earlier
commit from the push; repair history only with explicit approval. See the
[fixture sanitization record](../changelog/2026-11-30-fixture-sanitization.md).

## Edge Cases

- HMR is not PWA parity: the dev origin lacks manifest proxy/service worker parity,
  and the release-generated source download may be unavailable. Test release
  manifest/icons/cache behavior separately; see [preview limitations](../../deploy/dev/README.md#preview-limitations).
- Remote extraction uses unique private directories under `~/.foodie-releases/`
  and retains successful payloads (including preflight-only runs). Verified cold
  backups remain under `/opt/foodie/backups`. Keep retention bounded through
  manual ownership, backup and recovery review; never blanket-prune these paths,
  Docker volumes or shared caches.
- Failed extraction removes only its owned release directory. Transfer, checksum
  or extraction failure can leave a bounded upload
  `foodie-upload-<32hex>.tar.gz` in the VM user's home. Retain/report the **exact
  filename shown by gcloud** for separately reviewed cleanup; do not guess or
  delete by wildcard. A started rollout may still be running after a CLI error.
- Guarded failure recovery rolls back image/config only; **data is never
  automatically restored**. For manual rollback to an earlier compatible identity
  release, use the same deploy command with that known artifact and trusted SHA,
  preflight, a fresh off-VM backup and both apply confirmations. Backend changes
  and database migrations are outside this workflow; do not assume image rollback
  reverses migrations. Preserve verified backups and seek manual recovery if needed.

### CI source implemented — external activation pending

Parent workflows now implement PR/main checks and identity builds, plus manual
promotion of the **same successful main-push CI artifact**, without rebuilding.
This source/configuration is not yet an activated, validated production path.
See [CI/CD operations](ci-cd.md) for artifact retention, inherited typecheck gates,
external production reviewer/main restrictions, least-privilege OIDC/IAP setup,
read-only access validation and the repository opt-in gate. No automatic deploy,
IAM changes or production execution are authorized by this guide. Archived
`upstream/mealie/.github` files remain reference, not active parent CI.

## Related files

- [Dev wrapper](../../scripts/dev_foodie.py), [dev Compose](../../deploy/dev/compose.json),
  [dev entrypoint](../../deploy/dev/frontend.sh), [colocated dev README](../../deploy/dev/README.md)
- [Release CLI](../../scripts/release_foodie.py), [identity builder](../../scripts/build_identity_release.py),
  [packager](../../scripts/package_identity_release.py), [private path definitions](../../scripts/foodie_paths.py)
- [Source boundaries](../architecture/source-layout.md), [deployment boundaries](deployment.md),
  [private state and backups](private-state.md), [original rollout](identity-rollout.md)
- [Developer workflow validation](../changelog/2026-11-29-developer-workflow.md)
- [Source-layout migration evidence](../changelog/2026-11-29-source-layout.md)
