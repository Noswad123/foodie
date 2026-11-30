# Cloud public-launch gates

## Overview

Private cloud restore and original-account login after restart were reported
successful. Following the user's public activation, read-only checks confirmed
`foodie.jamal-dawson.com` resolves to `34.75.106.75` and HTTPS returns HTTP 200
through Caddy with a trusted Let's Encrypt certificate expiring February 27, 2027.
The earlier absent-DNS state is resolved. The dated installation snapshot is
in the [consolidation record](../changelog/2026-11-28-repository-consolidation.md);
it is not a live cloud check.

**Identity status:** Foodie is user-confirmed deployed. Reported public checks
verified branding, SVGs, themes, manifest and corresponding-source hash, not the
private VM receipt/data audit. The [identity rollout](../operations/identity-rollout.md)
preserves original release provenance. Subsequent releases use the
[developer workflow](../operations/developer-workflow.md), not bootstrap/DNS/TLS
activation. No IAM/GCS IAM, registry or CI changes are implied.

## API / Interfaces

Intended target: Google Cloud project `jamallin`, VM `foodie` in `us-east1-b`,
public IP `34.75.106.75`, DNS zone `jamal-dawson-com`, hostname
`foodie.jamal-dawson.com`. The existing homepage on Cloud Run must remain unchanged.
Use the user's authenticated workstation SDK for the identity transfer/operations,
not a separate cloud integration. The local workstation now has `gcloud`;
Bumblebee does not. Transfer Bumblebee → workstation → VM with `gcloud compute scp`.
Do not use the known-auth-broken Cloud Shell Web Preview. Installed `/opt/foodie`
configuration is not automatically synchronized from this repository.

## Data Flow

Public DNS/TLS is verified. Remaining acceptance/operational confirmations:

- [ ] Confirm a fresh cloud backup has been downloaded independently and protected;
      a source-side bundle does not satisfy this recovery gate.
- [ ] Confirm a strong, unique account password and review signup/household/recipe visibility.
- [ ] Confirm billing alerts and review the resource/cost envelope. The $4–$10
      monthly target is a budget goal, **not a hard spending cap**.
- [ ] Recheck runtime health and monitor headroom during Caddy startup and initial
      backup/import workloads; the reviewed baseline is not peak-load proof.
- [x] Verify the Foodie A record and public HTTPS without changing the existing
      Cloud Run website's hosting records.
- [ ] Verify signed-out privacy and authenticated account access on the public URL.
- [x] Package and roundtrip-test the final notice-build handoff
      `foodie-identity-ef35b151cc482ca4a64e.tar.gz`; exact hashes/sizes are in the
      [runbook](../operations/identity-rollout.md#release-identity).
- [x] Historical first-release provenance and parent suite recorded:
      98 total, 93 passed, 5 skipped; not a migration-suite result.
- [x] Foodie deployment user-confirmed with reported public name/theme/icons/source checks.
- [ ] Confirm original-account login and compare recipe/privacy fingerprints with
      the private VM receipt; public checks alone do not establish this gate.
- [x] Supersede separate fork publication/gitlink-update tasks: current source uses
      ordinary `client/` and `server/src/` files and the portable backend contract.
- [ ] Separately approve parent source publication and future CI; the migration is
      still uncommitted. No production action is required to complete source review.

Fresh current-cloud-backup download, strong unique password and billing-alert completion are
**not confirmed**. Do not infer completion from successful login or restore.
The public URL's successful response does not establish completion of these
safeguards. Confirm them as operational follow-ups; do not infer them from TLS.
Foodie product/rebranding acceptance is separate from infrastructure availability.

## Edge Cases

Foodie now uses its own Caddy-served certificate. The apex `jamal-dawson.com`
still serves an expired Google Trust Services certificate (expired February 23,
2026); `www.jamal-dawson.com` has valid Google-served HTTPS. Repairing the apex
mapping/certificate is a separate website task, not a reason to change Foodie's
DNS or point the main website at this VM.
The user explicitly deferred apex repair to the next-day follow-up; leave apex
and `www` unchanged during this identity work. Do not treat that follow-up as an
automatic repair or authorization to act now.
No restore, password reset, wildcard CORS change, or public port opening is needed
simply to diagnose a tunnel problem.
Web Preview is not a substitute for the tested workstation tunnel; its logs may
contain sensitive preview tokens and must not be republished.

## Example usage

Use the [private tunnel procedure](../operations/deployment.md) to review the
existing installation from the actual browser computer. Do not rerun bootstrap
or restore the source backup again. The [manual public-launch procedure](../operations/public-launch.md)
provides scoped commands for the operator after completing the safeguards; its
existence is not evidence of successful activation.
For future already-public app changes use the [developer workflow](../operations/developer-workflow.md),
not first-launch DNS/Caddy or bootstrap. Integration commit `2a8e691` remains
history; the identity/source-layout migration is uncommitted in the parent worktree.
A future reviewed parent commit publishes all normal files without a separate
fork/pin update. See the [source layout](../architecture/source-layout.md) and
[migration evidence](../changelog/2026-11-29-source-layout.md).

## Related files

- [Cloud Compose](../../deploy/gcloud/compose.yaml) and [Caddyfile](../../deploy/gcloud/Caddyfile)
- [Private-state and recovery safeguards](../operations/private-state.md)
- [Rebranding plan](rebranding.md)
