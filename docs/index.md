# Foodie documentation

Start with the [project README](../README.md). Current operations and future work
are deliberately separate from historical records.

- [Architecture](architecture/index.md): one-repository ownership, backend integrity and application boundaries.
- [Operations](operations/index.md): local execution, cloud boundaries, private state and recovery.
- [Plans](plans/index.md): Foodie product changes and public-launch prerequisites.
- [Changelog](changelog/index.md): dated consolidation, identity build and reported installation evidence.

**Identity status:** Foodie is user-confirmed deployed; reported public checks
verified branding, SVGs, themes, manifest and the final corresponding-source hash,
not the private VM receipt/data audit. Start with the
[developer and release workflow](operations/developer-workflow.md) for current
operations. The [identity rollout runbook](operations/identity-rollout.md) preserves
original release provenance; [release evidence](changelog/2026-11-29-identity-release.md)
remains historical, including known typecheck debt.

**Source status:** the physical migration to ordinary `client/` and `server/src/`
files is complete but uncommitted. Python still imports `mealie`; upstream origin
and release hashes are historical provenance, not a live gitlink. Read the
[canonical source layout](architecture/source-layout.md) and
[scoped migration record](changelog/2026-11-29-source-layout.md). Existing dated
changelog records are preserved unchanged.

For first use, read [deployment](operations/deployment.md) and
[private state and backups](operations/private-state.md). No documentation command
is authorization to deploy, expose data, reset passwords or repeat a restore.
