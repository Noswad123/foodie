# Foodie rebranding and product development

## Overview

The goal is a real Foodie product, not only a renamed domain. The public Mealie
fork exists and is pinned, but its source baseline is unmodified. No Foodie
rebrand or custom image has been built or deployed as part of this consolidation.

The user approved the [drumstick-and-sparkles identity](../../branding/README.md):
a golden chicken drumstick with a cream bone, three mint four-point sparkles,
and the matching sparkle over the wordmark's i. This replaces the initial
spoon-and-bowl concept and is the visual baseline for integration.
Light/dark vector lockups, an app icon, and PNG exports are prepared; they are
not yet wired into the fork, a container image, or the running site.

**Availability first:** the user deferred deeper fork updates until the restored
deployment had a working public HTTPS URL. Foodie's public DNS and trusted HTTPS
now pass read-only checks. Finish operational acceptance and keep source/image
changes separate from the main website's unrelated expired apex certificate.
See the [launch status](cloud-launch.md).

## API / Interfaces

Changes belong in `Noswad123/mealie` via `app/mealie`, not in the legacy Go/Svelte
prototype or solely in proxy configuration. First review `BRANDING_NAME=Foodie`
and logo/theme customization against the pinned version's supported interfaces.
Follow with deliberate behavior changes in the fork. Preserve upstream notices,
AGPL licensing and corresponding-source availability for modified network use.

## Data Flow

1. Review the locally implemented root source metadata/build-check integration;
   commit/publication remain separate, unperformed steps requiring authorization.
2. Apply the approved identity to the Foodie name, header/login logos, favicon/PWA
   icons, and light/dark theme in the fork. Preserve upstream/legal attribution.
   Test those surfaces before building or changing deployment image pins.
3. Review user-facing behavior changes independently of cosmetic work.
4. Build an identifiable image on a suitably resourced builder; test it.
5. Deliberately update the root fork pin and reviewed image configuration.
6. Deploy only after backup/rollback review and applicable launch gates.

Upstream merges are deliberate maintenance events, not automatic moving-branch
updates. Keep source/image provenance and recovery compatibility visible.

## Edge Cases

Passing source-integration checks does not establish frontend/backend correctness,
full Mealie build success, migration safety or cloud acceptance. The 1 GiB VM is
not a build machine. No automatic push, PR, deployment or DNS change is implied.
Do not apply Mealie's license to unrelated legacy code by assumption.

## Example usage

Review the [source relationship](../architecture/source-layout.md), then use
read-only `python3 scripts/build_foodie.py --check` in the prepared local checkout.
An actual `--build` is a separate explicit operation with a 4 GiB Docker-memory
minimum; it adds COMMIT/OCI provenance but never pushes or deploys. No build has
been run. Neither operation is public-launch approval.

## Related files

- [Fork source](../../app/mealie/README.md)
- [Architecture](../architecture/source-layout.md)
- [Deployment operations](../operations/deployment.md)
- [Cloud launch plan](cloud-launch.md)
