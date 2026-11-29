# 2026-11-28 — Repository consolidation

## Overview

The user-approved replacement of the old non-Git workspace with a clean checkout
of the actual public `Noswad123/foodie` repository preserved original `main`
history (`fd1c0b3`) and origin `git@github.com:Noswad123/foodie.git`.
The legacy Go/Svelte/Bun prototype and root PostgreSQL Compose remain unchanged.

## API / Interfaces

A real public fork, `https://github.com/Noswad123/mealie`, was created from
`mealie-recipes/mealie`, retaining parent-fork relationship and AGPL-3.0 licensing.
`app/mealie` is pinned to `c87f20d1293b6e7732afe1b25d07ed79152b75a8`
(`v3.31.0`), with local branch `foodie` and the original project as upstream remote.
The fork baseline is unmodified; Foodie rebranding is pending.

## Data Flow

The previous workspace was preserved outside Git at
`/home/jdawson/.local/share/foodie/workspace-before-git`. Four private directories
were moved, not copied, to `~/.local/share/foodie/state/`; no data was deleted and
no backward symlinks were introduced. Historical manifests retain their original
absolute paths. New helper source separates configuration from external state.

At handoff, `.gitmodules` and the gitlink were mechanically staged by submodule
addition; other edits were uncommitted. No new commits, pushes, PRs or automatic
deployments were performed. This is handoff provenance, not a live Git-status claim.
Source metadata (`app/upstream.json`) and the guarded `scripts/build_foodie.py`
helper are implemented locally. Default/`--check` validates source without Docker;
explicit `--build` requires at least 4 GiB Docker memory and adds COMMIT/OCI
provenance. It never pushes or deploys, and no build has been run.

The root integration remains uncommitted and unpublished on GitHub; current
`origin/main` clones still contain only the legacy app. The public Mealie fork
exists, but `foodie` is a local submodule branch and no changed application source
has been published. Recursive-clone integration instructions apply only after
the root integration is committed and published.

## Edge Cases

**User-reported cloud snapshot, not independently checked by this documentation task:**

- `jamallin` / `foodie` / `us-east1-b`, e2-micro, `34.75.106.75`; installed
  `/opt/foodie` unchanged. Intended hostname: `foodie.jamal-dawson.com`.
- Private restore worked; original-account login worked after restart.
- ORM counts: 145 recipes, 902 ingredients, 3 subrecipe links, 0 public recipes,
  1 private household; signup disabled. These are not historical Airtable totals.
- Mealie approximately 286 MiB against a 768 MiB cap; host approximately 233 MiB
  available, 39 MiB of 1 GiB swap used, 14 GiB disk free. Not peak-load proof.
- Caddy public profile disabled, DNS unchanged, existing Cloud Run homepage unchanged.
- Workstation IAP forwarding from port 18081 to VM localhost:9925 worked;
  Google Web Preview failed CORS/auth redirects. Sensitive preview-token values
  are intentionally not recorded here.
- Fresh cloud-backup download, unique password and billing alert were not confirmed;
  public launch remained gated.

Public history already tracks database/dump and PDF/recipe artifacts. No inspection,
removal or history rewrite was part of this documentation task; exposure review
remains separate.

## Validation

All 35 root operational/source-integration tests passed. Source pin, clean fork
checkout, fork origin, baseline ancestry, explicit local/cloud Compose rendering,
bootstrap shell syntax, ignored private paths, and tracked whitespace checks passed.
Tests cover state-root and nested-output symlink rejection using synthetic files.
Temporary test directories were disk-backed and cleaned. No application toolchains,
frontend/backend dependencies, or full Mealie build/test environment were installed.

The local Mealie container remained healthy on port 9925, using the same
`foodie_mealie-data` volume. Its uptime showed no restart during this operation.
No cloud runtime, DNS, authentication, or public-profile changes were made.

## Operational references

Use the current [deployment runbook](../operations/deployment.md), not archived
absolute paths or a repeat of bootstrap/restore. Source-integration/offline helper
checks are not evidence of a complete Mealie build or cloud deployment. This
record distinguishes completed root checks from the unrun full application build.

## Related files

- [Source relationships](../architecture/source-layout.md)
- [Private state and backups](../operations/private-state.md)
- [Rebranding](../plans/rebranding.md) and [public-launch gates](../plans/cloud-launch.md)
