# Foodie identity rollout

## Overview

**Foodie is user-confirmed deployed** at `https://foodie.jamal-dawson.com`.
Reported public checks verified `brandingName: Foodie`, SVG wordmark/icon, themes,
manifest and corresponding-source SHA-256
`94646445f5cf8f1e2f66fcdac3decdee34b368617d874590a13ae4dac98090fe`.
These establish public identity/source availability, not private VM receipt or
before/after data-audit proof. No production command was executed in this
documentation session. Use the [developer and release workflow](developer-workflow.md)
for current tooling. Original first-release hashes and validation below remain
historical evidence; the manual procedure is not an instruction to repeat cutover.

The frontend was compiled on a workstation, not the 1 GiB VM. The identity
Dockerfile has only pinned `FROM`, arguments/labels, approved branding `ENV` and
three `COPY` operations: compiled frontend, manifest metadata patch and branding.
It has no `RUN`, package/tool installation or entrypoint changes. The backend is
official Mealie 3.31.0 except manifest description/background metadata; DB models,
auth and recipe logic are unchanged. No backend wheel/full Python build was done.

## API / Interfaces

`rollout.py` uses Python 3.11 stdlib on the VM and accepts:

| Option | Effect |
| --- | --- |
| `--release-dir PATH` | Required extracted, private, non-symlink release directory |
| `--check` (default) | Read-only payload/runtime preflight; no build, stop, backup or config writes |
| `--apply` | Root-only image assembly, backup, app cutover and verification |
| `--confirm-off-vm-backup` | Required with apply, only after downloading a fresh current-cloud ZIP via the UI |

The operator asserts Google metadata for project `jamallin`, instance `foodie`,
zone `us-east1-b`, machine type `e2-micro`. It is not a general-purpose deployer.
Compose project stays `foodie-cloud`, data volume stays
`foodie-cloud_mealie-data`, and installed config stays `/opt/foodie/compose.yaml`.
The existing environment, network, Caddy, certificates and HTTPS/DNS are preserved.
Only the app image and approved branding environment are changed, using a captured
canonical Compose model serialized as JSON (valid YAML), installed mode `0600`.
Effective Compose/config captures are private and must not be pasted into reports.

The identity uses cream `#FFF8EA`, navy `#142C38`, mint `#6ED8C3` and gold
`#F4C66A`. Public branding settings use navy as light primary, mint as dark
primary and both accents, and gold as both secondary colors. Frontend helpers
provide the complementary cream/navy surfaces and contrast behavior.

### Release identity

These are supplied build results, not a newly inspected private release:

| Field | Value |
| --- | --- |
| Release | `identity-ef35b151cc482ca4a64e` (final notice build) |
| Local image | `foodie:identity-ef35b151cc482ca4a64e` |
| Built image ID | `sha256:80a91d3526318e5d9891ddeedaaed0b03f6fc662f12e400d50668c3027f8ca45` |
| Historical upstream baseline (not a current gitlink) | `c87f20d1293b6e7732afe1b25d07ed79152b75a8` |
| Official base | `ghcr.io/mealie-recipes/mealie:v3.31.0@sha256:97e21ac96e9a8d1ee15aaf558ba3f14998936b9d6f334e40ebb4c6c2127dc12f` |
| Uncommitted source snapshot SHA-256 | `90d71387a6ad3b38841b982fce8a2531a5032e81f6787239e9a818e062a3d259` |
| Corresponding-source archive SHA-256 | `94646445f5cf8f1e2f66fcdac3decdee34b368617d874590a13ae4dac98090fe` |
| Source download after deployment | `https://foodie.jamal-dawson.com/foodie-source.tar.gz` (13,379,937 bytes) |
| Release location | `~/.local/share/foodie/state/releases/identity-ef35b151cc482ca4a64e` |
| Compiled payload | Approximately 26.5 MiB |
| Final private handoff archive | `foodie-identity-ef35b151cc482ca4a64e.tar.gz` under `~/.local/share/foodie/state/releases/` |
| Handoff size | 21,533,144 bytes (about 20.5 MiB) |
| Handoff SHA-256 | `01e3fcc56391ac05ce14a555a57f12f957e601221e92c3e78a732ccc4feed5dd` |

Do not substitute the source-archive hash, source-snapshot hash or image ID for
the final handoff tar hash. No registry publication is required. The archive
contains full preferred app source, lockfile, license/notices, build instructions,
configuration and root identity Dockerfile. The UI's source link and Powered by
Mealie/upstream GitHub/sponsor credits are retained. AGPL obligations remain;
separate Git publication approval is not a substitute for serving source once
the modified image is applied. The corresponding-source README prominently
includes `Foodie Modifications - 2026-11-29`. This notice prompted the final
production rebuild with the same app code/environment and a new release revision.
Image IDs are local build results, not a promise of bit-identical images across
builders; verify payload/source hashes and the runtime contract as well.

The [single-repository migration](../architecture/source-layout.md) relocates
current source to `client/` and `server/src/`; Python imports and installed image
targets remain `mealie`. [Provenance](../../upstream/mealie/provenance.json) retains
the known identities above, formerly in `app/upstream.json`. None of these original
artifact hashes identify a newly generated migrated-source release. No separate
fork publication or parent gitlink update is now required; future publication is
one reviewed parent commit containing ordinary files.

## Data Flow

1. **Prepare off the VM.** The identity builder validates reviewed frontend plus
   manifest-only backend changes using the portable baseline inventory, hashes a working-tree snapshot and
   compiles using pinned Node 26/pnpm 12.18.0. It does not invent a Git commit.
   Metadata records parent HEAD and dirty state. The strict `build_foodie.py`
   clean-parent-source check still rejects this uncommitted migration.
   The packager verifies source/operator inventory hashes before refreshing it,
   adds reviewed rollout/audit scripts, validates the release and creates a new
   private tar without overwriting one. It includes directory entries and preserves
   asset build mtimes for HTTP ETag/service-worker cache validators.
2. **Transfer manually.** Move the handoff from Bumblebee to the workstation,
   then use the workstation's installed/authenticated `gcloud compute scp` to
   the intended VM. Bumblebee lacks the SDK. Extract only into a new private
   directory, without overwriting an existing release, after checking the actual
   handoff SHA-256 against the separately supplied packaging result. Do not use
   Cloud Shell Web Preview: its known authentication problem is unrelated.
3. **Preflight.** Validate checksummed inventory (250 MiB payload bound), source
   archive digest, baseline/version/platform and permitted copy-only Dockerfile.
   Inspect the canonical private Compose model, running app, cached pinned base,
   volume and resource/network contract. Check image base-layer prefix and
   inherited entrypoint, command, healthcheck, volumes, user and work directory.
   Check app HTTP version/signup state. No pull, build, stop or backup occurs.
4. **Apply only after safeguards.** Download and protect a fresh current-cloud
   ZIP through the app UI on a separate computer. Confirm unique password and
   billing alerts; these and the fresh backup download are not yet explicitly
   confirmed. Recheck the reported disabled signup/private recipe settings.
   Agree a short outage; stop recipe/settings edits during cutover.
    Apply-only `prepare_build_context` normalizes **only public image payload**
    under `frontend/`, `backend/` and `branding/` to directories `0755` and files
    `0644`, so runtime UID 1000 can read copied files even after restrictive-umask
    extraction. It rejects symlinks/hardlinks. The release root and operator files
    remain private (`0700`/`0600`); data/state directories are not normalized.
    Root apply captures private rollback provenance and assembles the tiny COPY-only
   image on the VM from the cached base with network disabled and no pull. This
   is not frontend or wheel compilation and does not waive the off-VM build rule.
5. **Budget storage before stopping.** After image assembly, estimate whole-volume
   apparent data bytes read-only. Archive budget is
   `max(2 * data_bytes + 64 MiB, 512 MiB)`. Require free space at least this budget
   plus a 1 GiB recovery floor and a **real allocated 256 MiB reserve**, then
   recheck after allocation. A preliminary preflight capacity check alone is not
   sufficient. If this fails, do not stop the app.
6. **Cold backup.** Stop only Mealie, not Caddy. Snapshot the whole SQLite data
   volume read-only into a new owned `0700` directory under
   `/opt/foodie/backups/pre-identity-…-<unique suffix>`. Archive output is
   file-size limited; verify checksum, tar members and gzip CRC before accepting
   it. Keep verified backups. They contain auth keys and private user data:
   **never upload them to Git or include them in public corresponding source.**
7. **Audit and cut over.** Run the stopped baseline audit using the old image
   with data mounted read-only, SQLite `query_only`, no WAL migration and a
   process-only console logging override (no data log writes). Record aggregate
   recipe/ingredient/subrecipe counts, related-data fingerprint and privacy/default
   hashes; never emit individual records or credentials. Atomically install the
   reviewed Compose model and recreate only `mealie` with `--no-deps --pull never`.
   Caddy stays up; brief public 502s are expected while the app is recreated.
8. **Verify.** Require a healthy expected image, version 3.31.0, Foodie name/theme,
   PWA manifest, branding SVG, icon hashes and source-download hash. Compare the
   complete before/after aggregate audit for equality. Store the root-private VM
   receipt at `/opt/foodie/identity-receipt.json`. A matching existing receipt
   triggers current identity/data checks without another cutover/backup.

## Edge Cases

- On failure, release the real reserve **before** rollback/config writes; remove
  only this run's owned **unverified** partial archive. Retain verified backups.
  Atomically restore the old config/image and restart only the old app as needed.
  **Data is not automatically restored.** Preserve the protected backup and seek
  manual recovery if old-app recovery fails. Never use `down -v`, wipe volumes,
  rerun bootstrap or restore an old source backup as troubleshooting.
- Catchable interruptions attempt recovery; forced termination/power loss needs
  manual inspection. Preserve private rollback metadata and the exact old image.
- This changes only Foodie's identity on the same hostname. No new TLS/DNS,
  IAM/GCS IAM, CI, registry or unrelated main-site changes. The apex
  `jamal-dawson.com` Google-managed certificate repair is explicitly deferred by
  the user to a separate follow-up; leave apex and `www` untouched.
- Supplied cloud status reports 145 recipes, 902 ingredient lines, three subrecipe
  links, zero public recipe flags, private defaults and signup disabled;
  this is not a new count or acceptance check. Verify current aggregates privately
  during the operator procedure. Disposable test fixtures are not production data.
- The baseline and modified frontend each have 282 type errors with zero
  new/increased diagnostics; typechecking is **not clean**. Full Python rebuilding
  remained unperformed at that validation point. Cloud deployment is now
  user-confirmed as qualified above; the dated evidence record is unchanged.
- Existing PWA/OS icon caches may require close/reopen or reinstall. Keep original
  account credentials; never reset passwords or weaken CORS to work around preview
  problems. A successful HTTP check does not prove manual account login.

## Example usage

These are **operator instructions, not commands executed here**. The final
handoff has been packaged and roundtrip-tested locally. Use that existing artifact,
not a regenerated archive with an assumed matching hash. On the laptop, using the
correct Bumblebee SSH account/configuration, copy it to Downloads, then to the VM:

```sh
scp jdawson@bumblebee.local:/home/jdawson/.local/share/foodie/state/releases/foodie-identity-ef35b151cc482ca4a64e.tar.gz ~/Downloads/
gcloud compute scp ~/Downloads/foodie-identity-ef35b151cc482ca4a64e.tar.gz \
  foodie:foodie-identity-ef35b151cc482ca4a64e.tar.gz \
  --project=jamallin --zone=us-east1-b --tunnel-through-iap
gcloud compute ssh foodie --project=jamallin --zone=us-east1-b --tunnel-through-iap
```

No Cloud Shell upload is needed. In that VM SSH session, verify the **outer tar**
hash before extracting. Create a new private directory; if it already exists,
stop and choose a reviewed fresh location rather than overwrite it:

```sh
umask 077
archive=foodie-identity-ef35b151cc482ca4a64e.tar.gz
release="$HOME/identity-ef35b151cc482ca4a64e"
printf '%s  %s\n' \
  01e3fcc56391ac05ce14a555a57f12f957e601221e92c3e78a732ccc4feed5dd \
  "$HOME/$archive" | sha256sum --check - &&
mkdir -m 700 "$release" &&
tar --no-same-owner --keep-old-files -xzf "$HOME/$archive" -C "$release" &&
sudo python3 "$release/rollout.py" --release-dir "$release" --check
```

Preserving archive modes with optional `tar --same-permissions` still requires
the private release root; do not recursively chmod the entire release or any data
directory. Apply handles only the public payload permissions. Any manual Compose
inspection must explicitly select `-p foodie-cloud -f /opt/foodie/compose.yaml`
and the `public` profile; never use the legacy root stack or recreate Caddy.

After preflight passes and the fresh off-VM backup is downloaded, run the apply
through a transient systemd service. It survives SSH disconnection and does not
restart or loop the rollout automatically:

```sh
unit="foodie-identity-$(date -u +%Y%m%dT%H%M%SZ)"
sudo systemd-run --unit="$unit" \
  --property=Type=exec \
  --property=After=docker.service \
  --property=Requires=docker.service \
  --property=TimeoutStopSec=600 \
  /usr/bin/python3 "$release/rollout.py" --release-dir "$release" \
  --apply --confirm-off-vm-backup
sudo journalctl --unit="$unit" --follow
```

Ctrl+C stops only the journal viewer, not maintenance. Wait for verified success
or an explicit recovery result; do not start another rollout while one is active.
The exclusive installer lock also rejects concurrent apply attempts. Preserve
the reported protected backup directory and do not publish effective configs.

After success, open the public URL: inspect root title/logo, `/api/app/about`
(`brandingName: Foodie`, version `3.31.0`, signup false), theme, favicon/PWA and
`/foodie-source.tar.gz` hash. Manually sign in with the user's original account,
review light/dark desktop/mobile header and login, and compare current recipe
aggregates/hash with the private receipt. Do not publish the receipt or audit data.
Record actual cloud acceptance separately; a built image is not deployment proof.

## Related files

- [Source/build boundaries](../architecture/source-layout.md)
- [Release validation evidence](../changelog/2026-11-29-identity-release.md)
- [Remaining identity work](../plans/rebranding.md) and [cloud gates](../plans/cloud-launch.md)
- [Identity builder](../../scripts/build_identity_release.py), [asset generator](../../scripts/generate_identity_assets.py),
  [packager](../../scripts/package_identity_release.py)
- [Dockerfile](../../deploy/identity/Dockerfile), [rollout operator](../../deploy/identity/rollout.py),
  [read-only audit](../../deploy/identity/audit.py)
- [Deployment boundaries](deployment.md) and [private-state safeguards](private-state.md)
