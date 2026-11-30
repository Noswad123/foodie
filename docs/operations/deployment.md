# Deployment boundaries and local execution

## Overview

Local fallback and cloud bootstrap Compose templates select upstream Mealie
v3.31.0; they do not describe the installed cloud identity image. The legacy
Go/PostgreSQL root Compose, Dockerfile and makefile have been retired and removed.
Active Docker/Compose configs are only under `deploy/` and `server/docker/`;
root `.dockerignore` remains the full-source build security policy. This source
cleanup does not stop or change existing local/cloud services or volumes.

Foodie is user-confirmed deployed, with reported public branding/source checks,
not a private VM receipt/data-audit verification. Use the
[developer and release workflow](developer-workflow.md) for isolated HMR and
subsequent app-only releases; the [identity rollout runbook](identity-rollout.md)
preserves original provenance. Do not rerun bootstrap or first-launch DNS steps.
The active source is ordinary `client/` and `server/src/` in one repository;
the backend's installed Python namespace stays `mealie`. Archived upstream
configuration is not active parent CI/tooling. See the canonical
[source layout](../architecture/source-layout.md).

## API / Interfaces

| Installation | Compose identity | Persistent recipe volume | Access |
| --- | --- | --- | --- |
| Local | `foodie`, `deploy/local/compose.yaml` | `foodie_mealie-data` | `127.0.0.1:9925` |
| Cloud | `foodie-cloud`, installed `/opt/foodie/compose.yaml` | `foodie-cloud_mealie-data` | App VM `127.0.0.1:9925`; public HTTPS through Caddy |

Local restart policy is `no`, signup is disabled, and SQLite data is mounted at
`/app/data`. Always use the explicit local project and file selection below.
Cloud source configuration is under `deploy/gcloud/`; editing it does not update
the already installed `/opt/foodie` files.

Cloud bootstrap image pins (`deploy/gcloud/compose.yaml`, not the installed app image):

- Mealie `v3.31.0@sha256:97e21ac96e9a8d1ee15aaf558ba3f14998936b9d6f334e40ebb4c6c2127dc12f`
- Caddy `2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0`

## Data Flow

Local Compose → published image → named Docker volume. Helper state is separate
from that volume; see [private state](private-state.md).

For a new cloud installation only, `create_cloud_bundle.py` makes a fresh source
backup plus an allowlisted private handoff. `setup-vm.sh` requires that handoff,
root, Debian 12 and matching VM metadata; verifies checksums; refuses to overwrite
an existing installation; installs runtime prerequisites; and starts only Mealie.
It does not restore data, change DNS or enable Caddy. This is a bootstrap installer,
**not an everyday deployment command**, and must not be rerun on the existing VM.

## Edge Cases

- Preserve project/volume names during maintenance. Do not use `down -v`, remove
  volumes or initialize a replacement volume to fix login or upgrade problems.
- Caddy is behind the `public` profile and already serves public HTTPS as reported.
  Keep it running during identity cutover. Only its fixed container address is
  trusted for forwarding headers. Its third-party Go binary is unrelated to the
  retired application source and is retained.
- The existing cloud restore succeeded per the user's report. Do not restore it again
  merely because bootstrap's final message says a new installation needs a restore.
- A 768 MiB Mealie cap and 1 GiB VM do not establish peak-load safety. Build images
  with app compilation elsewhere; the strict full-source helper requires at least
  4 GiB Docker memory for `--build` and that full build has not been run. The
  separate identity build completed off the VM. Only tiny cached-base COPY-only
  assembly is permitted on the VM by the identity operator; no frontend/wheel compile.
- Configuration checks and offline helper tests prove neither a full upstream
  Mealie build nor cloud deployment success. See the
  [identity release record](../changelog/2026-11-29-identity-release.md) for newer
  scoped validation; historical consolidation evidence remains historical.

## Example usage

From the repository root, read-only configuration validation:

```sh
docker compose -p foodie -f deploy/local/compose.yaml config --quiet
```

Optional local execution—**mutates Docker state and may pull an image**:

```sh
docker compose -p foodie -f deploy/local/compose.yaml up -d mealie
docker compose -p foodie -f deploy/local/compose.yaml ps
```

Open `http://localhost:9925` on the computer running Docker. Authenticated cloud
operations use the user's CLI; private browser access needs that CLI on the
browser computer. An authorized workstation IAP tunnel example is:

```sh
gcloud compute ssh foodie --project jamallin --zone us-east1-b --tunnel-through-iap \
  -- -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18081:127.0.0.1:9925 \
  || printf '%s\n' 'Tunnel stopped; check the error above.'
```

This is a live cloud connection, not a validation command. Run it on the actual
computer whose browser opens `http://localhost:18081`. A tunnel in Cloud Shell
terminates there, not on the workstation. Google Web Preview previously failed
with CORS/auth redirects and exposed a preview token in browser logs; do not
republish those logs, enable wildcard CORS or reset passwords to work around it.
The private tunnel does not authorize public activation.

## Related files

- [Local Compose](../../deploy/local/compose.yaml)
- [Cloud Compose](../../deploy/gcloud/compose.yaml), [Caddyfile](../../deploy/gcloud/Caddyfile),
  [bootstrap installer](../../deploy/gcloud/setup-vm.sh)
- [Offline bundle/config tests](../../tests/test_cloud_bundle.py)
- [Cloud launch plan](../plans/cloud-launch.md)
