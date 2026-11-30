# 2026-11-29 — Single-repository source layout

## Overview

The physical source migration is complete in the prepared Foodie worktree:
ordinary `client/`, `server/src/` and `upstream/mealie/` files replace the nested
Mealie checkout. The migration and identity edits remain uncommitted. This record
does not claim publication, deployment or a clean-parent full-source build.
The [source-layout contract](../architecture/source-layout.md) is authoritative
for current paths and behavior; earlier dated changelog files remain unchanged.

## API / Interfaces

- Active frontend is `client/`; backend source, tests, dev tools, Docker recipe,
  `pyproject.toml` and `uv.lock` are under `server/`.
- Setuptools automatic discovery maps Python `mealie` to physical `src` through
  `package-dir = {mealie = "src"}`, without `packages.find`. Imports, console
  entry point and installed `mealie/` resource paths remain unchanged.
- Original upstream README/AGENTS/license/configs/docs/`.github` are retained in
  `upstream/mealie/` as reference, not active parent CI or root mise tooling.
- Former `app/upstream.json` is now `upstream/mealie/provenance.json`. Baseline
  `c87f20d1293b6e7732afe1b25d07ed79152b75a8` and known original identity hashes
  are historical provenance, not a current gitlink or new artifact identity.
- The portable 639-file backend inventory pins upstream Git blob IDs, including
  assets. The guard rejects drift except the required manifest file's contents;
  `uv.lock` and project/dependency groups stay fixed. Runtime validation needs no
  nested Git object database.

## Data Flow

The migration used a transient Git index strictly for owned physical moves, then
restored staging. Supplied migration verification established **1,794 byte-exact
renames before mechanical path changes**. `.gitmodules` and the nested Git pointer
were removed; `.git/modules/mealie` history was retained without Git-config edits.
At handoff the index had no staged changes (no net staging); no commit or push
was made. This documentation pass performs no Git operations. Legacy Go/Svelte
source, makefile and history remain preserved, not active app entry points.

Dev/release commands remain the same, now consuming `client/` and `server/src/`.
The 42 locale imports changed paths mechanically, not translation text. Preferred
source archives filter client/server/upstream files and explicit build inputs,
excluding DBs, secrets, Git and caches. The identity builder records parent HEAD
and truthful dirty state. The strict full-source builder instead requires a clean
parent commit. Future publication is one reviewed parent commit with ordinary
files; separate fork publication/pin updates are superseded. Future CI uses normal
checkout, builds once and manually promotes the same artifact; no CI was activated.

### Supplied focused validation

These results were supplied by the migration agent, not rerun by the documentation
writer. They are scoped evidence, not a root-suite or production acceptance claim.

| Check | Reported result / boundary |
| --- | --- |
| Dev smoke | Passed actual copied-source edit v1 → v2 at the same browser origin; frontend/backend process identities stayed stable |
| Frontend Vitest | All 785 tests in 71 files passed |
| Isolated backend/API | Login and logos verified using disposable state |
| Real wheel and editable packaging | Passed with cached setuptools 84.2.1 on host Python 3.14.8; all source assets installed under `mealie/`, editable `import mealie` mapped to `server/src` |
| Portable integrity | All 639 backend files accounted for; 638 non-manifest files unchanged |
| Configuration/static checks | Docker Compose configuration and shell syntax passed |
| Canonical fixtures | All 18 server fixture ZIPs preserved; explicit `server/.gitignore` exceptions make them trackable |

### Final integrated validation

- Root discovery with the Docker-context opt-in enabled: **169 tests, 161 passed,
  8 skipped**. Skips cover separately invoked integration/packaging checks; mocked
  rollback error messages in this suite are not production incidents.
- The full workstation UI build, image assembly, package, private extraction,
  copy-only rebuild and **all four runtime integrations passed**. Browser checks
  and live/stopped-app audits used disposable local state, never production data.
- Complete snapshots contain **all 66 Vue pages**, including all nine Data
  Management routes. Generated router registrations reference existing component
  chunks for all nine routes. All **47 canonical fixtures**, including 18 ZIPs,
  match the new pinned [fixture inventory](../../upstream/mealie/test-fixtures.json).
- All **785 frontend tests** passed. Complete-tree typechecking reports **285
  baseline / 285 modified diagnostics, zero new or increased**. This is inherited
  error parity, not clean typechecking. The earlier 282/282 runs excluded real
  `data` source directories and are superseded for migration acceptance.
- A real Docker context export verified the exact allowed sentinel files and
  excluded environment files, Git, dependencies, generated output, private state
  and unrelated legacy files. Root [`.dockerignore`](../../.dockerignore) works
  with the installed legacy builder as well as BuildKit; Dockerfile-specific
  ignores alone do not protect legacy builds. The corresponding-source download
  remains permitted, and the root ignore policy is included in source archives.
- Exact public baseline fetching succeeded; no historical Git fallback was needed.

Review found and fixed the inherited overly broad `data`/`backups` source filter
and the missing effective root-context boundary. Fixture exceptions are restricted
to immutable upstream inventory entries, not arbitrary private files. The real
context test also caught parent-directory exceptions admitting unintended files;
the corrected policy passed. One browser run sampled markup before asynchronous
styles loaded. The probe now waits for the asserted theme colors, and the final
complete release validation passed. Intermediate test-harness failures and their
owned artifacts were cleaned before final acceptance.

No backend dependencies were installed for the packaging check; it is not a full
backend runtime install or production image build. Native uv was not installed/
tested. No backend pytest collection was run: imports/fixtures can mutate a DB.
All agent-owned validation runs were reported cleaned. No production, fallback
or persistent dev-stack changes were made. The legacy tracked-private-data review
is unchanged and unresolved.

## Edge Cases

- Baseline comparison uses the exact original public upstream commit in a retained
  disk cache, with verified free space and run-local `TMPDIR`. First use/cache
  mismatch can fetch publicly; a valid cache works without that fetch. The first
  actual public fetch succeeded during this validation. Historical Git may seed an offline
  validation cache, but it is not a runtime dependency of the source guard.
- Original first-release hashes/evidence are unchanged in the
  [rollout table](../operations/identity-rollout.md#release-identity) and earlier
  changelog records. A rebuilt migrated snapshot has its own identity.
- Foodie is user-confirmed deployed with reported public identity/source checks;
  this migration is not new cloud acceptance or private receipt/data-audit proof.

## Example usage

Use the unchanged isolated local workflow from the prepared root:

```sh
python3 scripts/dev_foodie.py up
python3 scripts/dev_foodie.py logs
python3 scripts/dev_foodie.py down
python3 scripts/dev_foodie.py test
python3 scripts/dev_foodie.py lint
```

These mutate local Docker state; they were not executed by this documentation
pass. See the [current workflow](../operations/developer-workflow.md) for readiness,
local credentials, storage and release-promotion safeguards. A normal clone needs
no `--recurse-submodules`, but cannot reproduce unpublished worktree changes.

## Related files

- [Source layout](../architecture/source-layout.md), [documentation index](../index.md)
- [Provenance](../../upstream/mealie/provenance.json), [backend inventory](../../upstream/mealie/backend-baseline.json)
- [Source guard](../../scripts/source_contract.py), [contract tests](../../tests/test_source_contract.py)
- [Python packaging](../../server/pyproject.toml), [production recipe](../../server/docker/Dockerfile)
- [Publication follow-ups](../plans/rebranding.md), [cloud safeguards](../plans/cloud-launch.md)
