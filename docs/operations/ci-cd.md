# CI and manual production promotion

## Overview

Parent-repository CI and manual deployment are implemented in source, **not yet
activated/validated as an operational production path**. External GitHub/GCP/VM
setup and acceptance remain operator work; this page does not assert live
provisioning or authorize deployment. No deployment is authorized this session.
Archived `upstream/mealie/.github` workflows are not parent CI.

This is an identity-only pipeline over pinned Mealie 3.31.0: no backend drift
except the approved manifest patch, database migrations, or dependency upgrades
are supported. The inherited typecheck gate rejects new/increased diagnostics
against the pinned upstream baseline; **success does not mean zero type errors**.

## API / Interfaces

| Interface | Contract |
| --- | --- |
| `Foodie CI` (`ci.yml`) | PRs targeting `main` and pushes to `main`: offline checks, then identity build |
| `Deploy Foodie` (`deploy.yml`) | Manual `workflow_dispatch` on `main` only; no push or `workflow_run` deployment |
| `run_id` | Exact successful, completed **push-to-main Foodie CI run ID in this repository**, not a SHA or release ID |
| `confirm_off_vm_backup`, `confirm_edits_paused` | Both must be true: fresh current-cloud backup downloaded off the VM and recipe/settings edits paused |
| Repository variable `FOODIE_DEPLOY_ENABLED` | Must equal the string `true`; set only after external setup and read-only access validation |
| `production` environment variables | `GCP_WORKLOAD_IDENTITY_PROVIDER` and `GCP_DEPLOY_SERVICE_ACCOUNT` (GitHub configuration variables, not JSON keys) |

The CLI target is fixed to **`jamallin / us-east1-b / foodie`**. This is not a
provisioner or a general-purpose target selector, and no automatic IAM changes
are made.

### External setup before enabling deployment

Protect `main` with required reviews and the **Offline checks** and **Identity
build** status checks before relying on CI as a merge gate. Restrict changes to
workflows, release tooling and production configuration to trusted reviewers.
Actions are pinned to full commit SHAs; review upstream updates deliberately.

1. Create/configure GitHub environment **`production`** with required reviewers,
   main-only deployment restrictions and **prevent self-review**. Confirm the
   repository's GitHub plan/visibility supports protected environments with
   required reviewers. Referencing `environment: production` in YAML does **not**
   install these protections; do not rely on an implicitly created environment.
2. Configure GCP Workload Identity Federation and service-account impersonation.
   Map and condition supported OIDC claims to the **exact repository numeric ID,
   owner, `refs/heads/main`, production environment and deploy workflow**
   (`.github/workflows/deploy.yml` on `main`). Use `workflow_ref` and/or
   `job_workflow_ref` as supported mapped claims; do not assume reusable-workflow
   claims exist for this direct workflow. Validate actual claim availability and
   fail closed. Trust must not admit PR code, forks, other workflows or branches;
   a repository-name-only trust condition is insufficient.
3. Grant only the needed service-account impersonation and VM access: IAP tunnel
   access restricted to the intended instance/resource and **destination port 22**,
    instance lookup (`compute.instances.get`) and required project lookup
    permissions. Validate the IAP firewall/network path as well as IAM. Configure
    the appropriate OS Login permissions or an approved SSH account/key mechanism
    for this VM's policy. Where OS Login requires it, narrowly grant
    `iam.serviceAccounts.actAs` on the VM's attached service account; this is
    distinct from CI deploy-account impersonation. A metadata-key setup instead
    needs approved key registration permissions or preconfigured keys. The account needs a private writable
   home, Python 3.11+, and noninteractive sudo authorization for the reviewed
   rollout/preflight, `systemd-run` and journal inspection. Root rollout requires
   the existing Docker/Compose/systemd installation; SSH alone is not sufficient.
   Review privilege boundaries explicitly: executing packaged rollout code as root
   is powerful. Do not grant broad Owner/Editor roles or use long-lived JSON keys.
4. Populate the two environment variables above. **First validate OIDC, IAP, SSH
   and sudo authorization using read-only access** (identity/target inspection,
   sudo policy and service/journal reads), without uploading a release or running
   apply. The CLI's default deploy preflight still uploads/extracts files, so it
   is not a wholly read-only access test. Confirm target/runtime compatibility
   privately, then set the repository opt-in variable to `true` only after setup
   and validation. This documentation performs none of those operations.

## Data Flow

1. CI checks run bounded offline helper/source-contract/fixture tests and secret
   scans of both the checkout and `HEAD`. The identity job requires checks to pass,
   a clean checkout and exact `GITHUB_SHA`. It pulls the pinned amd64 backend base,
   runs all frontend Vitest, compares type diagnostics, generates static assets,
   builds the copy-only identity image and packages once, off the VM.
2. Both PR and main builds retain review evidence (manifest, typecheck comparison,
   bounded stage logs, including available failure evidence) for **7 days**.
   Only successful main-push identity builds upload the promotable
   `foodie-identity-<run_id>-<run_attempt>` artifact for **14 days**. PR artifacts
   are not production releases. CI itself has read-only contents permission and
   no production OIDC authentication.
3. Manual dispatch validates the selected run through the GitHub API, including
   repository, workflow path, push event, main branch, success, SHA and current
   run attempt. After environment approval, it downloads only that attempt's
   artifact. Before cloud authentication it checks `release.json` provenance,
   exact file set, release/image identity, size and outer handoff SHA-256.
4. Short-lived OIDC authentication precedes the existing release CLI's IAP upload,
   remote checksum/extraction and preflight, then explicit
    `--apply --confirm-off-vm-backup --ci-safe-output`. CI-safe output suppresses
    remote preflight/rollout stdout and stderr and does not fetch the private
    journal, including for historical packaged rollout scripts. Actions logs retain
    the service unit and exit status, not production audits/fingerprints. Inspect
    detailed journals privately on the VM. **No rebuild** occurs during promotion; the
   VM only assembles the existing copy-only payload over its cached pinned base.
   The [guarded rollout](identity-rollout.md#data-flow) owns cold backup, app-only
   cutover, audit and verification; Caddy and persistent volume identity remain.

### Runner resources and retention

Jobs use GitHub-hosted **x64 `ubuntu-24.04`** runners with Python 3.12 and Docker.
Checked storage must be disk-backed with at least **8 GiB free**. The frontend
container uses `--memory 4g`, `--memory-swap 6g`, and CPU cap
`min(4, available CPUs)`; allow host overhead. Cold runs pull pinned backend/Node
images, fetch the pinned public typecheck baseline and install frozen-lockfile
packages from public registries. Network access and cold-pull capacity are needed.

No new Actions caching is configured (including no setup-node npm cache).
Builder-local npm/pnpm/baseline caches are not cross-run Actions caches. Each job
uses an owned directory under `${XDG_CACHE_HOME:-$HOME/.cache}/agent-test-runs`,
sets disk-backed `TMPDIR` and redirects helper state there. Workflow cleanup runs
with `always()` after preparation and checks ownership before deleting that job
directory. Builder cleanup removes its run/container; shared caches remain.
Forced runner loss can bypass cleanup; report cleanup failures rather than
claiming deletion succeeded.

Remote retention is separate: successful extracted payloads (even preflight-only)
remain in `~/.foodie-releases/`; failed transfers/checks can leave individual
`foodie-upload-<32hex>.tar.gz` files (handoffs are capped at 250 MiB). Verified cold
backups remain under `/opt/foodie/backups`. An operator must keep uploads, payloads
and backups bounded through manual ownership/recovery review; no automatic remote
pruning exists. Preserve exact reported paths; never wildcard-delete releases,
backups, volumes or shared caches.

## Edge Cases

- Source and offline tests are not evidence of a hosted cold-run success or
  installed access. Validate the first hosted CI run and external access/setup
  before enabling production promotion.
- An expired/missing artifact or mismatched provenance blocks promotion. Do not
  replace it with PR output or rebuild and claim the old artifact's identity/hash.
  Review the selected run attempt and its evidence, not just its commit message.
- CI superseded runs may cancel, but production concurrency has
  `cancel-in-progress: false`. Never auto-cancel or automatically retry a running
  cutover. A remote systemd rollout can outlive SSH, runner timeout or cancellation.
  Preserve the printed `foodie-identity-<32hex>` service name and inspect its
  journal/outcome before another dispatch; the rollout lock is additional defense,
  not permission to overlap deployments.
- Rollback to an old release requires a trusted successful main CI run/artifact
  with provenance and hash intact, compatibility review, a **new current-cloud
  off-VM backup**, paused edits and fresh production approval. Dispatch its run ID
  while retained; for a separately preserved trusted archive use the
  [manual release procedure](developer-workflow.md#preflight-then-separately-approved-apply).
  Failure recovery restores image/config only, **never automatically restores the
  database**. Old images do not reverse migrations; backend/DB compatibility
  outside this identity contract requires a separate recovery plan.

## Example usage

After external setup and separate rollout authorization, in GitHub Actions select
**Deploy Foodie → Run workflow → main**. Enter the exact successful main-push CI
`run_id`, affirm both backup/pause confirmations, then obtain the independent
`production` review. This is a production mutation, not a validation example;
do not dispatch it merely to test configuration.

For an already-started rollout, the following reads the reported remote journal
via IAP (replace the placeholder with the exact printed unit):

```sh
python3 scripts/release_foodie.py status --unit foodie-identity-<32hex>
```

Inspect the private receipt/audit and perform the browser/PWA acceptance in the
[rollout runbook](identity-rollout.md#example-usage). Do not publish private logs,
effective configuration, receipts, credentials or user data.

## Related files

- [CI workflow](../../.github/workflows/ci.yml), [manual deploy workflow](../../.github/workflows/deploy.yml),
  [Actions adapter](../../scripts/ci_foodie.py)
- [Identity builder](../../scripts/build_identity_release.py), [packager](../../scripts/package_identity_release.py),
  [release CLI](../../scripts/release_foodie.py)
- [Developer workflow](developer-workflow.md), [deployment boundaries](deployment.md),
  [private state/backups](private-state.md), [identity rollout](identity-rollout.md)
