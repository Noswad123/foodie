# Foodie identity and source-publication follow-ups

## Overview

The approved [drumstick-and-sparkles identity](../../branding/README.md) is now
implemented and **user-confirmed deployed** with trusted HTTPS. Reported public
checks verified branding, SVGs, themes, manifest and corresponding-source hash,
not the private VM receipt/data audit. Historical concept and consolidation
records describe earlier stages, not today's implementation status.

The final notice build is `foodie:identity-ef35b151cc482ca4a64e`, including the
corresponding-source README notice `Foodie Modifications - 2026-11-29`. See the
[canonical release values](../operations/identity-rollout.md#release-identity)
for exact source/image/handoff hashes and sizes; earlier candidates are superseded.

## API / Interfaces

The active `client/` implements the Foodie name, header/login/register/setup branding,
title/meta, light-cream/dark-navy contrast helpers, logos, favicon/PWA icons and a
visible corresponding-source link. Backend changes are confined to manifest
description/background metadata; DB models, auth and recipes remain unchanged.
Upstream credits, sponsor/GitHub links and AGPL licensing are retained. Not every
translation or engine internal is renamed.

The completed physical migration uses ordinary `client/`, `server/src/` and
`upstream/mealie/` files. Python remains package `mealie`, with setuptools mapping
it to `src`; no mass import rename is needed. The portable inventory now enforces
the backend/asset/dependency baseline, replacing the submodule contract. The strict
full-source builder requires a clean parent checkout and rejects the uncommitted
migration; the identity builder accepts a truthful reviewed dirty snapshot.
See the [canonical source contract](../architecture/source-layout.md).

## Data Flow

- [x] Integrate approved artwork and identity into the fork.
- [x] Compile frontend off the VM and build a copy-only pinned-backend image.
- [x] Validate focused frontend tests, production generation and disposable
      container/browser/data-preservation integrations; see the
      [release record](../changelog/2026-11-29-identity-release.md).
- [x] Package the final private handoff, record actual size/SHA-256, and pass its
      restrictive-permission roundtrip plus all four actual integration reruns.
- [x] Historical first-release parent suite: 98 total, 93 passed, 5 skipped,
      including the added context/package-mtime/handoff tests.
- [x] Preserve `source_modified: true` and final `identity-ef35b151cc482ca4a64e`
      metadata in [relocated provenance](../../upstream/mealie/provenance.json).
- [x] Parent removed old failed candidates and superseded images/source directories/
      handoff packages after ownership and inactive-use checks; final release/image/
      handoff and shared Node cache retained. No source data or backups deleted.
- [ ] Confirm current-cloud backup download, unique password and billing alerts.
- [x] User confirmed Foodie deployed; reported public identity/source checks passed.
- [ ] Confirm private receipt/data-audit acceptance, original-account login and
      remaining desktop/mobile/browser/PWA checks; do not repeat cutover to do so.
- [x] Supersede the old separate-fork publication/gitlink-update task with the
      one-repository source contract; physical migration is complete.
- [ ] Review and approve parent source publication separately. A future parent
      commit includes all ordinary files; no separate fork/pin operation is needed.
- [ ] Record the main agent's full root-suite and baseline comparison results in
      the [migration record](../changelog/2026-11-29-source-layout.md); focused
      migration checks do not establish that broader gate.

## Edge Cases

Historical typecheck evidence was 282 baseline errors and 282 modified errors,
with zero new/increased diagnostics under the same pinned checker. That is not a
current migration result. Focused wheel/editable packaging tests do not establish
a full dependency install, production image build, backend pytest or cloud acceptance.
The 1 GiB VM may assemble the tiny copy-only image but must not compile the app.
No TLS/DNS, IAM, registry, GCS or CI changes are part of the identity cutover.
The unrelated apex certificate repair is explicitly deferred; leave apex/www alone.

## Example usage

Read the [runbook](../operations/identity-rollout.md) before transferring or
applying anything. Its default VM `--check` is read-only; `--apply` is a separate
root-only operation gated by an independently downloaded fresh cloud backup.
Existing installed PWAs may need closing/reopening or reinstalling for OS-cached
icons. Behavioral changes and upstream merges remain separate reviewed work.

## Related files

- [Source architecture](../architecture/source-layout.md)
- [Identity rollout](../operations/identity-rollout.md)
- [Cloud launch gates](cloud-launch.md)
- [Identity release evidence](../changelog/2026-11-29-identity-release.md)
