# Foodie identity release — implemented and built, not cloud deployed

This record uses the supplied build-tool date, November 29, 2026. Results below
were reported by the parent build/validation workflow, not rerun by this
documentation-only update. Historical November 28 consolidation/concept records
remain unchanged.

## Overview

The user-approved Foodie name, drumstick-and-sparkles logos, palette, favicon and
PWA identity are implemented in the local Mealie fork. Focused changes cover
header/login/register/setup and title/meta, new branding/theme helpers for
light-cream/dark-navy contrast, static icons and a visible corresponding-source
download. Powered by Mealie, upstream GitHub/sponsor credits and AGPL notices
remain. This is not a rename of every translation or engine internal.

Only backend `manifest.py` description/background metadata changed. DB models,
auth and recipes are unchanged. The official pinned Mealie 3.31.0 backend is
reused without a Python wheel rebuild. A production frontend was compiled off
the VM with pinned Node 26/pnpm 12.18.0, then copied over the cached base with a
no-RUN Dockerfile and no package/tool/entrypoint changes.

The final corresponding-source README adds the prominent dated notice
`Foodie Modifications - 2026-11-29`. A new production build used the same app
code/environment with a new release revision; the values below supersede the
earlier candidate, not the preserved November 28 histories.

## API / Interfaces

The [canonical rollout runbook](../operations/identity-rollout.md#release-identity)
records complete hashes, base pin and source provenance for
`foodie:identity-ef35b151cc482ca4a64e`. Built image ID:
`sha256:80a91d3526318e5d9891ddeedaaed0b03f6fc662f12e400d50668c3027f8ca45`.
The compiled payload is about 26.5 MiB; the full corresponding-source archive is
13,379,937 bytes. The final handoff is 21,533,144 bytes (about 20.5 MiB) with SHA-256
`01e3fcc56391ac05ce14a555a57f12f957e601221e92c3e78a732ccc4feed5dd`.
Its filename is `foodie-identity-ef35b151cc482ca4a64e.tar.gz` under
`~/.local/share/foodie/state/releases/`. The runbook records the distinct final
snapshot/source-archive hashes. Payload validation includes both rollout tools;
image IDs need not be identical across builders.

The parent `2a8e691` integration commit (`incorporate mealie`) exists. Fork
branding changes remain uncommitted and the root gitlink remains baseline
`c87f20d…`. The separate identity builder records a reviewed content-hashed source
snapshot, not a new Git commit. The strict full-source builder still rejects the
dirty worktree as designed; it was neither disabled nor loosened. No commits or
pushes were made by this identity work. `app/upstream.json` now records the
final release fields and `source_modified: true`. Git publication/pinning
remains a separate user-authorized operation.

## Data Flow

Reported validation for this release:

| Validation | Result and boundary |
| --- | --- |
| Final root suite | 98 total: 93 passed, 5 opt-in image/handoff tests skipped |
| Final handoff roundtrip | 1 passed: private extraction with restrictive 0600/0700 modes, prepared image context, copy-only test-image build |
| Explicit integration rerun | All 4 actual integrations passed again against the final roundtrip image in disposable cache-backed data, not production |
| HTTP integration | Branding/theme, favicon/PWA and corresponding-source hash verified |
| Chromium integration | Actual browser, light/dark login, fixture authentication, desktop/mobile header |
| Data preservation | Active aggregate DB fingerprint and stopped read-only cold audit matched |
| Frontend Vitest | 18 passed across 4 files |
| Production generation | `pnpm generate` passed |
| Typecheck comparison | 282 baseline errors, 282 modified errors, 0 new/increased diagnostics |

Typecheck comparison used the same pinned `vue-tsc 3.1.4`, TypeScript `5.9.3`
and pnpm `12.18.0`. The bounded regression report documents inherited debt;
**this is not a clean typecheck**. Do not add the opt-in run to the root suite
as though all 98 passed in that invocation. These tests do not prove production
data safety or live cloud acceptance.

The roundtrip verifies restrictive extraction cannot leave public payload unreadable
by runtime UID 1000. Apply-only context preparation sets only frontend/backend/
branding directories to `0755` and files to `0644`, rejects symlinks/hardlinks,
and leaves the release root/operator files private and data/state untouched.
Packaging preserves asset build mtimes and directory entries, and verifies the
source/operator hash inventory before refresh. No compiler/package tools run on
the VM.

## Edge Cases

- No full Python/backend build, actual-source host UV or `node_modules`
  installation, cloud rollout, DNS/TLS change or production-data testing occurred.
- All owned build/test containers and temporary cache trees were reported removed.
  Shared Node image (about 1.78 GB) and `~/.cache/foodie-build-cache` (about 799 MB)
  were intentionally retained/reused for repeat builds. The product image/release
  are intentionally retained.
- Resolved failed-candidate directories and the superseded bare-hex-color image
  and release were removed after exact ownership and active-use checks. The final
  image, source/release evidence, handoff archive and reusable caches remain.
- The preceding candidate and its old handoff/package were removed after the
  final roundtrip passed and exact ownership/active-use checks completed. No
  source data, operational backups, or shared package caches were deleted.
- Cloud still serves original Mealie at the Foodie hostname. Fresh current-cloud
  backup download, strong unique password and billing-alert completion are not
  explicitly confirmed. Apex certificate repair is deferred, not part of identity.

## Example usage

Follow the [manual operator runbook](../operations/identity-rollout.md): transfer
the finalized handoff, verify its real checksum, run read-only VM `--check`, then
apply only after backup/security gates and explicit operator review. Final public
identity, original-account login and private data/hash receipt verification must
be recorded after the actual cutover; they are not claimed by this record.

## Related files

- [Source architecture](../architecture/source-layout.md)
- [Identity rollout](../operations/identity-rollout.md)
- [Remaining identity work](../plans/rebranding.md)
- [Cloud launch gates](../plans/cloud-launch.md)
