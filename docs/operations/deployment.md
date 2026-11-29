# Deployment boundaries and local execution

## Overview

Local and cloud Compose configurations currently run upstream Mealie v3.31.0.
They do not deploy fork source or a Foodie-branded image. The root
`docker-compose.yml` belongs to the unchanged legacy Go/PostgreSQL stack: it
contains default development credentials, PostgreSQL 16 and public port bindings.
Never select it for Mealie.

## API / Interfaces

| Installation | Compose identity | Persistent recipe volume | Access |
| --- | --- | --- | --- |
| Local | `foodie`, `deploy/local/compose.yaml` | `foodie_mealie-data` | `127.0.0.1:9925` |
| Cloud | `foodie-cloud`, installed `/opt/foodie/compose.yaml` | `foodie-cloud_mealie-data` | VM `127.0.0.1:9925` until public gate |

Local restart policy is `no`, signup is disabled, and SQLite data is mounted at
`/app/data`. Always use the explicit local project and file selection below.
Cloud source configuration is under `deploy/gcloud/`; editing it does not update
the already installed `/opt/foodie` files.

Cloud image pins (authoritative configuration: `deploy/gcloud/compose.yaml`):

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
- Caddy is behind the `public` profile. Do not activate it before launch gates pass.
  Only its fixed container address is trusted for forwarding headers.
- The existing cloud restore succeeded per the user's report. Do not restore it again
  merely because bootstrap's final message says a new installation needs a restore.
- A 768 MiB Mealie cap and 1 GiB VM do not establish peak-load safety. Build images
  elsewhere; the build helper requires at least 4 GiB Docker memory for `--build`.
  No build has been run and the helper never pushes or deploys.
- Configuration checks and offline helper tests prove neither a full upstream
  Mealie build nor cloud deployment success. See the dated consolidation record
  for the root test results and their scope.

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
