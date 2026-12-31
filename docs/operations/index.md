# Operations

- [Developer and release workflow](developer-workflow.md): isolated Docker HMR,
  ordinary `client/` source, off-VM build/package, SDK-laptop promotion and guarded rollback.
- [CI and manual production promotion](ci-cd.md): implemented workflow source,
  external activation gates, immutable artifacts and protected OIDC/IAP deployment.
- [Deployment boundaries and local execution](deployment.md): explicit Compose
  selection, volume identity, cloud bootstrap and tunnel access.
- [Private state and backups](private-state.md): external paths, helper interfaces,
  archive provenance and destructive-restore safeguards.
- [Public hostname and HTTPS launch](public-launch.md): manual, scoped DNS/Caddy
  activation reference for the already-public restored deployment; not an identity rollout.
- [Foodie identity rollout](identity-rollout.md): built release provenance, private
  handoff, read-only preflight, cold backup, app-only cutover and rollback boundaries;
  original release history is preserved; Foodie is now user-confirmed deployed.

Foodie is already public; remaining safeguards are tracked in the
[cloud launch plan](../plans/cloud-launch.md), not authorization to repeat activation.

[All documentation](../index.md)
