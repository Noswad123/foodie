# Private state and backups

## Overview

Keep source/configuration in the checkout and private operational data outside it.
The preserved old non-Git workspace is at
`/home/jdawson/.local/share/foodie/workspace-before-git`. Its code, docs, tests and
local Compose are historical material, not the current deployment interface.
The private directories were **moved, not copied**, into
`/home/jdawson/.local/share/foodie/state/{backups,exports,imports,secrets}`.
No data was deleted and no backward symlinks point into the repository.

Non-secret relocation map (paths only; contents are private):

| Former workspace directory | External state destination |
| --- | --- |
| `/home/jdawson/Projects/foodie/backups` | `/home/jdawson/.local/share/foodie/state/backups` |
| `/home/jdawson/Projects/foodie/exports` | `/home/jdawson/.local/share/foodie/state/exports` |
| `/home/jdawson/Projects/foodie/imports` | `/home/jdawson/.local/share/foodie/state/imports` |
| `/home/jdawson/Projects/foodie/secrets` | `/home/jdawson/.local/share/foodie/state/secrets` |

The archive is separate from active state. Its directory permissions are an
owner-managed protection step, not a permission check performed by these docs.
Historical manifests keep old absolute paths as provenance; the map is not an
instruction to rewrite those records or create compatibility symlinks.

## API / Interfaces

`scripts/foodie_paths.py` defines `REPO_ROOT` for checked-in configuration and
`STATE_ROOT` for helper state. Default state is `~/.local/share/foodie/state`;
`FOODIE_STATE_DIR` may override it with an absolute path (home expansion supported).
Empty/relative overrides and paths resolving inside the source checkout are
rejected, including an external symlink pointing into the checkout. Choose an
external private location.
Private output-directory creation also rejects symlinked `backups`/`exports`
directories and any output parent resolving into the checkout.

| Helper | Effect |
| --- | --- |
| `save_mealie_token.py` | Hidden interactive token prompt, local validation, exclusive private token write; no overwrite |
| `mealie_api.py` | Authenticated localhost-only API client; direct invocation reads profile/preferences/counts |
| `backup_mealie.py` | Creates server backup and downloads checked ZIP plus checksum manifest under `backups/` |
| `create_cloud_bundle.py` | Fresh v3.31.0 source backup plus private allowlisted archive under `exports/` |

The client uses `http://127.0.0.1:9925` and `secrets/mealie-token`, rejects
non-private/non-regular token files, refuses redirects, disables environment
proxies and accepts only local `/api/` paths. It is not configured for the
workstation cloud tunnel on port 18081.

## Data Flow

Admin token → local API → server-side backup → ZIP integrity check → external
backup file and SHA-256 manifest. Bundling verifies that checksum, includes only
the three cloud deployment files, backup and generated metadata/checksums, and
excludes token files. **The bundle still contains sensitive account data.**
Neither helper changes account passwords, cloud authentication, DNS or deployment.

Historical manifests deliberately retain old absolute paths as provenance.
Historical import scripts now reside in the archive and may require explicit
relocation review before use. Do not silently rewrite manifests or recreate
old in-repository private paths to make them run.

## Edge Cases

- Backups need administrator privileges. Multiple new server backups appearing
  concurrently cause refusal to guess; failed/ambiguous runs need review.
- ZIP integrity and checksums detect corruption, not successful application recovery.
  Preserve an independently downloaded backup and plan a separate recovery test.
- `--private-default` changes the household default for **new** recipes only,
  after backing up; it is not a conversion of every existing recipe's visibility.
- API restores are destructive. Before any separately approved restore, preserve
  the entire destination Data volume and make a fresh destination backup. A zero
  recipe count alone is not permission to discard accounts/settings. The original
  source has already been restored to cloud: do not repeat that restore now.
- Existing public history already tracks database/dump files under `shared/db`
  and PDF/raw recipe assets. Ignore rules do not untrack them. A separate exposure
  review must decide what remediation is appropriate; this work performs no
  deletion, history rewrite or inspection of those artifacts.

## Example usage

After reviewing the target and state path, these commands are **mutating**, not
offline checks. Run from the root on the local Mealie host; never paste a token
into command arguments or documentation:

```sh
python3 scripts/save_mealie_token.py
python3 scripts/backup_mealie.py --label pre-import
```

For an explicitly approved new private handoff, `python3 scripts/create_cloud_bundle.py`
creates a new source backup and archive; it does not deploy or restore it.
Protect all outputs and keep them outside Git. A fresh source handoff is not a
fresh backup downloaded from the current cloud installation.

## Related files

- [Path definitions](../../scripts/foodie_paths.py) and [API client](../../scripts/mealie_api.py)
- [Token saver](../../scripts/save_mealie_token.py), [backup helper](../../scripts/backup_mealie.py),
  [bundle helper](../../scripts/create_cloud_bundle.py)
- [Path/client tests](../../tests/test_foodie_paths.py) and [token tests](../../tests/test_save_mealie_token.py)
- [Deployment](deployment.md) and [launch gates](../plans/cloud-launch.md)
