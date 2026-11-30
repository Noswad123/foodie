# 2026-11-29 — Developer workflow

## Established

The user confirmed the Foodie identity deployment. Public checks found Foodie
metadata, approved SVGs, theme and manifest, and the expected corresponding-source
SHA-256 recorded in the [original release](2026-11-29-identity-release.md).
These checks do not constitute a private VM receipt or database audit.

The [developer workflow](../operations/developer-workflow.md) now provides:

- A Docker-only `foodie-dev` stack, loopback UI on 3000 and backend on 9926,
  with its own data volume, pinned Node/pnpm/backend, and read-only source mounts.
- Workstation build/package and standalone SDK-workstation deploy/status commands.
  Deployment defaults to upload and read-only preflight; production apply requires
  explicit flags and a fresh off-VM backup confirmation.
- Support for committed frontend-only descendants of the pinned backend baseline,
  accurate source provenance, full Vitest execution and inherited-type-error
  regression checks. The strict full-backend source builder is unchanged.

## Validation

- Root Python discovery: **130 tests, 124 passed, 6 opt-in skipped**, with
  `ResourceWarning` treated as errors and an explicit disk-backed `TMPDIR`.
  Expected rollback failures in this suite are mocked scenarios, not VM actions.
- Disposable Docker smoke: healthy backend, local API proxy, rendered login,
  fixture authentication, desktop/mobile logos and real host-edit HMR.
  Chromium observed a copied login template change from `v1` to `v2` in the same
  document; browser time origin and both containers' process/start identity stayed
  unchanged. The actual source checkout was not modified for this test.
- Full frontend Vitest in that stack: **71 files, 785 tests passed**.
- Dev Compose validation, shell/JavaScript syntax and whitespace checks passed.
- Review caught and fixed packager imports writing bytecode into the inventoried
  release. A normal-interpreter subprocess regression exercises the real CLI and
  validator, proves bytecode is enabled, and verifies the release remains clean.

No full production frontend build, real SDK deployment, disconnect experiment,
new private production audit or CI execution was performed for this change.
The deployment client is tested with mocked SDK/systemd calls and real local
archive extraction, including checksum and unsafe-member rejection. Typechecking
is not represented as clean; each future build compares against upstream debt.

## Cleanup and remaining work

All owned disposable containers, seven volumes per smoke run, networks, copied
source, browser processes/profiles and run directories were removed. Shared caches,
the existing local fallback and production were left intact. One shell cleanup
trap initially used zsh's read-only `status` variable; the empty owned directory
was explicitly removed, and the final runner used a corrected trap successfully.

The new tooling was not committed or pushed. Reviewed fork publication and the
parent gitlink update remain prerequisites for reproducible fresh checkouts and
future CI. CI/CD is not configured; the recommended next phase promotes the same
CI-built artifact through manual production approval, using OIDC/IAP rather than
long-lived JSON service-account keys.
