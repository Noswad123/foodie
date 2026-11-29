# Cloud public-launch gates

## Overview

Private cloud restore and original-account login after restart were reported
successful. Following the user's public activation, read-only checks confirmed
`foodie.jamal-dawson.com` resolves to `34.75.106.75` and HTTPS returns HTTP 200
through Caddy with a trusted Let's Encrypt certificate expiring February 27, 2027.
The earlier absent-DNS state is resolved. The dated installation snapshot is
in the [consolidation record](../changelog/2026-11-28-repository-consolidation.md);
it is not a live cloud check.

## API / Interfaces

Intended target: Google Cloud project `jamallin`, VM `foodie` in `us-east1-b`,
public IP `34.75.106.75`, DNS zone `jamal-dawson-com`, hostname
`foodie.jamal-dawson.com`. The existing homepage on Cloud Run must remain unchanged.
Use the user's local SDK or Cloud Shell for authorized operations, not a separate
cloud integration. Installed `/opt/foodie` configuration is not automatically
synchronized from this repository.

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

## Related files

- [Cloud Compose](../../deploy/gcloud/compose.yaml) and [Caddyfile](../../deploy/gcloud/Caddyfile)
- [Private-state and recovery safeguards](../operations/private-state.md)
- [Rebranding plan](rebranding.md)
