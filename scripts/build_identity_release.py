#!/usr/bin/env python3
"""Build Foodie's frontend on a workstation; never push or deploy.

Run: python3 scripts/generate_identity_assets.py
Then: python3 scripts/build_identity_release.py --build
Requires Docker, a cached pinned Mealie base, and public npm access. The Node
image and shared package caches remain on disk. All run-local dependencies and
containers are removed. The output directory is a copy-only Docker context.
The preferred-source archive includes this procedure, environment, lockfiles,
upstream build recipe, licenses, and the complete filtered app worktree.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import uuid

from foodie_paths import REPO_ROOT, STATE_ROOT, private_directory
from source_contract import BASE_COMMIT, BASE_URL, blob_id, fixture_inventory, validate_source

BASE_IMAGE = "ghcr.io/mealie-recipes/mealie:v3.31.0@sha256:97e21ac96e9a8d1ee15aaf558ba3f14998936b9d6f334e40ebb4c6c2127dc12f"
SOURCE_URL = "https://foodie.jamal-dawson.com/foodie-source.tar.gz"
TESTS = ["app/lib/branding.test.ts", "app/components/global/AppLogo.test.ts",
         "app/components/global/BaseFoodieSource.test.ts", "app/pages/register/index.test.ts"]
ENV = {"BRANDING_NAME": "Foodie", "BRANDING_LOGO_PATH": "/app/branding/foodie-icon.svg",
       "THEME_LIGHT_PRIMARY": "#142C38", "THEME_LIGHT_ACCENT": "#6ED8C3",
       "THEME_LIGHT_SECONDARY": "#F4C66A", "THEME_DARK_PRIMARY": "#6ED8C3",
       "THEME_DARK_ACCENT": "#6ED8C3", "THEME_DARK_SECONDARY": "#F4C66A"}
CHECKER = {"vue-tsc": "3.1.4", "typescript": "5.9.3", "pnpm": "12.18.0"}
SOURCE_README = """# Foodie Corresponding Source

## Foodie Modifications - @MODIFICATION_DATE@ (UTC)

Foodie modifies frontend identity/assets and PWA manifest metadata from Mealie
v3.31.0. Backend behavior outside PWA manifest metadata, authentication behavior,
and database behavior remain unchanged.

This archive contains the modified Mealie application and Foodie identity build
inputs. Mealie baseline: c87f20d1293b6e7732afe1b25d07ed79152b75a8 (v3.31.0).
Source Git HEAD: @SOURCE_COMMIT@. Uncommitted changes: @UNCOMMITTED@.
See source-metadata.json for the recorded source provenance.
Mealie and its modifications use AGPL-3.0; retain upstream/mealie/LICENSE and all
upstream copyright and third-party notices. See upstream/mealie/CONTRIBUTING.md.
No runtime database, credentials, Git metadata, or build dependencies belong here.
The single-repository archive includes filtered tracked and untracked client,
server and upstream source. New frontend files are intentional worktree inputs;
the portable backend inventory still rejects all drift except manifest.py.
Application data-management routes are source, not runtime data. Test data is
limited to the byte-verified original fixtures pinned in upstream/mealie/test-fixtures.json;
local test data, backups and runtime directories are excluded.

## Rebuild Without Git Metadata

Use a workstation, not the 1 GiB deployment VM. Extract the downloaded archive
into a new directory. Run these commands from the extraction root. Copy the
original downloaded archive (kept one directory above this root) before the build
so the rebuilt application also offers the corresponding-source download:

```sh
cp ../foodie-source.tar.gz client/public/foodie-source.tar.gz
docker build --platform linux/amd64 -f server/docker/Dockerfile --target production --build-arg COMMIT=@SOURCE_REVISION@ -t foodie:source-rebuild .
docker run --env-file Foodie-identity.env --mount type=bind,src=\"$PWD/branding\",dst=/app/branding,readonly -p 9000:9000 foodie:source-rebuild
```

The monorepo Dockerfile uses client/ and server/ with the repository root as
context. It pins Node 26 and pnpm 12.18.0 and builds both frontend
and backend. It does not forward FOODIE_BRANDING_REVISION into the frontend
stage. That build uses the functional revision fallback in client/app/lib/branding.ts.
For a distinct revision, set FOODIE_BRANDING_REVISION in that frontend build stage
before pnpm generate. This manual build need not reproduce compiled bytes or
the release image ID. The identity-only builder requires the original Git checkout;
the full-source command above works without Git metadata. Baseline typechecking
uses an exact public upstream commit in a retained, single-commit disk cache;
it does not require the historical nested Git repository.

Foodie-identity.env lists public branding and theme settings, not credentials.
The branding bind mount supplies BRANDING_LOGO_PATH. Add your own persistent
/app/data mount and application configuration separately; this example supplies
no user data, auth changes, database, secrets, or cloud operations.
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def allowed_source(name, fixture_paths=()):
    path = PurePosixPath(name)
    forbidden = {".git", "node_modules", ".nuxt", ".output", "dist", "__pycache__",
                 ".venv", ".cache", "secrets", "credentials", ".temp",
                 ".ssh", ".aws", ".gnupg", ".pytest_cache", ".mypy_cache", ".ruff_cache",
                 "coverage", "htmlcov", ".coverage", "build"}
    return (not path.is_absolute() and ".." not in path.parts
            and not forbidden.intersection(path.parts)
            and (not {"data", "backups"}.intersection(path.parts)
                 or name.startswith(("client/app/", "frontend/app/"))
                 or (name.startswith("server/tests/data/") and name in fixture_paths))
            and not any(p.endswith(".egg-info") for p in path.parts)
            and not any(p == ".env" or p.startswith(".env.") for p in path.parts)
            and path.name != "foodie-source.tar.gz"
            and path.suffix.lower() not in {".db", ".sqlite", ".sqlite3", ".pem", ".key", ".pyc"})


def source_files(root=REPO_ROOT):
    validate_source(root)
    fixtures = fixture_inventory(root)
    top = subprocess.check_output(["git", "-C", str(root), "rev-parse", "--show-toplevel"], text=True).strip()
    if Path(top).resolve() != root.resolve():
        raise ValueError("Source must be the parent repository root")
    head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    names = subprocess.check_output(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"]).decode().split("\0")
    files = {}
    # Canonical fixtures must survive even user/global Git ignore rules.
    for name in sorted((set(names) | fixtures.keys() | {"upstream/mealie/test-fixtures.json"}) - {""}):
        if not name.startswith(("client/", "server/", "upstream/mealie/")) or not allowed_source(name, fixtures):
            continue
        path = root / name
        resolved = path.resolve()
        if not resolved.is_relative_to(root.resolve()):
            raise ValueError("Unsafe source symlink: " + name)
        target_name = resolved.relative_to(root.resolve()).as_posix()
        if not allowed_source(target_name, fixtures) or not target_name.startswith(("client/", "server/", "upstream/mealie/")):
            raise ValueError("Unsafe source symlink: " + name)
        if name in fixtures and (path.is_symlink() or resolved != path.absolute()):
            raise ValueError("Unsafe test fixture symlink: " + name)
        if path.is_file():
            data = path.read_bytes()
            if name in fixtures and blob_id(data) != fixtures[name]:
                raise ValueError("Test fixture integrity failed: modified canonical fixture: " + name)
            files[name] = data
    extras = [".dockerignore", "scripts/build_identity_release.py", "scripts/generate_identity_assets.py",
              "scripts/foodie_paths.py", "scripts/source_contract.py", "scripts/build_foodie.py",
              "deploy/identity/Dockerfile", "tests/test_identity_release.py"]
    extras += ["branding/" + n for n in ("foodie-icon.svg", "foodie-icon-mono.svg", "foodie-logo.svg", "foodie-logo-dark.svg")]
    for name in extras:
        if not (root / name).resolve().is_relative_to(root.resolve()):
            raise ValueError("Unsafe source input: " + name)
        files[name] = (root / name).read_bytes()
    # Validate the exact bytes being distributed, not just the live worktree.
    validate_source(root, files=files)
    fixture_inventory(root, files=files)
    files["identity-build-env.json"] = (json.dumps(ENV, sort_keys=True, indent=2) + "\n").encode()
    files["Foodie-identity.env"] = ("".join(k + "=" + v + "\n" for k, v in ENV.items())).encode()
    dirty = bool(subprocess.check_output(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"]))
    metadata = {"base_commit": BASE_COMMIT, "source_commit": head, "uncommitted": dirty,
                "modification_date": datetime.now(timezone.utc).date().isoformat()}
    files["source-metadata.json"] = (json.dumps(metadata, sort_keys=True, indent=2) + "\n").encode()
    files["README-Foodie-source.md"] = (SOURCE_README
        .replace("@MODIFICATION_DATE@", metadata["modification_date"])
        .replace("@SOURCE_COMMIT@", head)
        .replace("@UNCOMMITTED@", str(dirty).lower())
        .replace("@SOURCE_REVISION@", head + ("+workingtree" if dirty else ""))).encode()
    return files


def diagnostic_key(line):
    line = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
    match = re.match(r"^(.*?)\(\d+,\d+\): error (TS\d+): (.*)$", line)
    if match:
        path, code, message = match.groups()
        path = path.replace("\\", "/")
        path = re.split(r"(?:^|/)(?:frontend|client)/", path, maxsplit=1)[-1]
        return path.removeprefix("./"), code, " ".join(message.split())
    match = re.match(r"^error (TS\d+): (.*)$", line)
    if match:
        return "<global>", match[1], " ".join(match[2].split())
    return None


def compare_typechecks(baseline, modified):
    increases = modified - baseline
    return {"baseline_errors": sum(baseline.values()), "modified_errors": sum(modified.values()),
            "new_errors": sum(increases.values()),
            "increases": [{"file": k[0], "code": k[1], "message": k[2], "count": n}
                          for k, n in sorted(increases.items())]}


def cleanup_run(name, run):
    result = subprocess.run(["docker", "rm", "--force", name], capture_output=True)
    if result.returncode and b"No such container" not in result.stderr:
        raise RuntimeError("Container cleanup failed; preserved run " + str(run) + ": " + result.stderr.decode())
    shutil.rmtree(run)


def source_hashes(files):
    return {name: digest(data) for name, data in sorted(files.items())}


def identity(files):
    inputs = {"files": source_hashes(files), "base_image": BASE_IMAGE,
              "base_commit": BASE_COMMIT, "env": ENV}
    return "identity-" + digest(json.dumps(inputs, sort_keys=True).encode())[:20]


def source_archive(files, destination):
    with destination.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as zipped:
        with tarfile.open(fileobj=zipped, mode="w") as archive:
            for name, data in sorted(files.items()):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mode = 0o755 if name.endswith(".sh") else 0o644
                archive.addfile(info, io.BytesIO(data))


def inventory(release):
    return {p.relative_to(release).as_posix(): {"sha256": digest(p.read_bytes()), "bytes": p.stat().st_size}
            for p in sorted(release.rglob("*")) if p.is_file()
            and p.relative_to(release).as_posix() not in {"manifest.json", "SHA256SUMS"}}


def write_manifest(release, manifest):
    manifest["files"] = inventory(release)
    (release / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    (release / "SHA256SUMS").write_text("".join(v["sha256"] + "  " + k + "\n" for k, v in manifest["files"].items()))


def disk_directory(path):
    private_directory(path)
    fs = subprocess.check_output(["findmnt", "-n", "-o", "FSTYPE", "-T", str(path)], text=True).strip()
    if fs in {"tmpfs", "ramfs"}:
        raise ValueError("Build storage must be disk-backed: " + str(path))
    if shutil.disk_usage(path).free < 8 * 1024**3:
        raise ValueError("Build requires 8 GiB free disk space")


def baseline_archive(packages, temporary):
    """Retain only the pinned, depth-one public baseline in the shared disk cache."""
    repository = packages / ("mealie-baseline-" + BASE_COMMIT + ".git")
    environment = {**os.environ, "TMPDIR": str(temporary)}
    with (packages / "mealie-baseline.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not repository.exists():
            subprocess.run(["git", "init", "--bare", str(repository)], check=True, env=environment,
                           stdout=subprocess.DEVNULL)
        git = ["git", "--git-dir=" + str(repository)]
        cached = subprocess.run(git + ["rev-parse", "--verify", "FETCH_HEAD^{commit}"],
                                capture_output=True, text=True, env=environment)
        if cached.returncode or cached.stdout.strip() != BASE_COMMIT:
            subprocess.run(git + ["fetch", "--depth=1", "--no-tags", BASE_URL, BASE_COMMIT],
                           check=True, env=environment)
        for revision in ("FETCH_HEAD^{commit}", BASE_COMMIT + "^{commit}"):
            actual = subprocess.check_output(git + ["rev-parse", "--verify", revision],
                                             text=True, env=environment).strip()
            if actual != BASE_COMMIT:
                raise ValueError("Typecheck baseline commit mismatch: " + actual)
        return subprocess.check_output(git + ["archive", BASE_COMMIT, "frontend",
                                       "mealie/repos/seed/resources/units/locales"], env=environment)


def build(root=REPO_ROOT):
    files = source_files(root)
    source_metadata = json.loads(files["source-metadata.json"])
    release_id = identity(files)
    release = STATE_ROOT / "releases" / release_id
    private_directory(release.parent)
    if release.exists():
        raise ValueError("Release already exists; do not overwrite: " + str(release))
    release.mkdir(mode=0o700)
    cache = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache")))
    runs, packages = cache / "agent-test-runs", cache / "foodie-build-cache"
    disk_directory(runs)
    disk_directory(packages)
    name = "foodie-identity-" + uuid.uuid4().hex
    run = Path(tempfile.mkdtemp(prefix=name + "-", dir=runs))
    manifest = {"release_id": release_id, "image_tag": "foodie:" + release_id,
                "base_image": BASE_IMAGE, "base_commit": BASE_COMMIT,
                **source_metadata,
                "backend_version": "v3.31.0", "platform": "linux/amd64",
                "backend_patches": ["mealie/routes/spa/manifest.py"],
                "frontend_tests": {}, "frontend_build": False, "source_url": SOURCE_URL}
    def interrupted(signum, frame):
        raise KeyboardInterrupt("Build interrupted")
    old = {s: signal.signal(s, interrupted) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        snapshot = run / "source"
        for relative, data in files.items():
            target = snapshot / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        frontend = snapshot / "client"
        for test in TESTS:
            if not (frontend / test).is_file():
                raise ValueError("Missing required frontend test: " + test)
        baseline = run / "baseline"
        baseline.mkdir()
        (run / "tmp").mkdir()
        baseline_tar = baseline_archive(packages, run / "tmp")
        with tarfile.open(fileobj=io.BytesIO(baseline_tar)) as archive_input:
            for member in archive_input:
                if member.isfile() and allowed_source(member.name):
                    target = baseline / member.name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive_input.extractfile(member).read())
        hashes = source_hashes(files)
        (release / "source-files.json").write_text(json.dumps(hashes, sort_keys=True, indent=2) + "\n")
        archive = frontend / "public/foodie-source.tar.gz"
        source_archive(files, archive)
        manifest["source_sha256"] = digest(archive.read_bytes())
        manifest["snapshot_sha256"] = digest(json.dumps(hashes, sort_keys=True).encode())
        dockerfile = files["deploy/identity/Dockerfile"]
        (release / "Dockerfile").write_bytes(dockerfile)
        node = re.search(r"FROM (node:26@sha256:[0-9a-f]{64})", files["server/docker/Dockerfile"].decode()).group(1)
        subprocess.run(["docker", "image", "inspect", BASE_IMAGE], check=True, stdout=subprocess.DEVNULL)
        if subprocess.run(["docker", "image", "inspect", node], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
            subprocess.run(["docker", "pull", "--platform", "linux/amd64", node], check=True)
        command = ["docker", "run", "--detach", "--name", name, "--label", "io.foodie.build-run=" + name,
                   "--platform", "linux/amd64", "--user", f"{os.getuid()}:{os.getgid()}",
                   "--memory", "4g", "--memory-swap", "6g", "--cpus", str(min(4, os.cpu_count() or 1)),
                   "--mount", f"type=bind,src={run},dst=/build",
                   "--mount", f"type=bind,src={run / 'tmp'},dst=/tmp",
                   "--mount", f"type=bind,src={packages},dst=/cache",
                   "--workdir", "/build/source/client",
                   "--env", "HOME=/build", "--env", "TMPDIR=/tmp",
                   "--env", "npm_config_cache=/cache/npm", "--env", "NODE_OPTIONS=--max-old-space-size=3072",
                   "--env", "FOODIE_BRANDING_REVISION=" + release_id]
        for key, value in ENV.items():
            command += ["--env", key + "=" + value]
        subprocess.run(command + [node, "sh", "-c", "exec sleep infinity"], check=True, stdout=subprocess.DEVNULL)

        def stage(label, directory, script, typecheck=False):
            print("Stage: " + label, flush=True)
            cmd = ["docker", "exec", "--workdir", directory, name, "sh", "-c",
                   "export PATH=/build/toolchain/node_modules/.bin:$PATH; set -eu; " + script]
            counts, tail = Counter(), bytearray()
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            try:
                for line in process.stdout:
                    tail.extend(line)
                    del tail[:-95000]
                    key = diagnostic_key(line.decode(errors="replace"))
                    if key:
                        counts[key] += 1
                status = process.wait()
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait()
                process.stdout.close()
                (release / (label + ".log")).write_bytes(tail)
            print(f"Stage: {label}: exit={status}, diagnostics={sum(counts.values())}", flush=True)
            if status and (not typecheck or not counts or status != 2):
                raise RuntimeError(f"{label} failed ({status}); see {release / (label + '.log')}")
            return counts

        modified_dir = "/build/source/client"
        baseline_dir = "/build/baseline/frontend"
        stage("toolchain", modified_dir, "npm install --prefix /build/toolchain pnpm@12.18.0 vue-tsc@3.1.4 typescript@5.9.3")
        prepare = "pnpm install --frozen-lockfile --store-dir /cache/pnpm; pnpm exec nuxt prepare"
        stage("baseline-prepare", baseline_dir, prepare)
        original_errors = stage("baseline-typecheck", baseline_dir, "vue-tsc --noEmit -p tsconfig.json", typecheck=True)
        stage("modified-prepare", modified_dir, prepare)
        stage("vitest", modified_dir, "pnpm exec vitest run")
        manifest["frontend_tests"]["vitest"] = {"passed": True, "scope": "all", "required_files": TESTS}
        modified_errors = stage("modified-typecheck", modified_dir, "vue-tsc --noEmit -p tsconfig.json", typecheck=True)
        comparison = compare_typechecks(original_errors, modified_errors)
        report = {**comparison, "baseline_commit": BASE_COMMIT, "checker": CHECKER, "node_image": node,
                  "normalization": "file, TS code, whitespace-normalized first-line message; ignore line, column and snapshot prefix",
                  "baseline_by_file": dict(Counter({p: sum(n for k, n in original_errors.items() if k[0] == p)
                                                    for p in {k[0] for k in original_errors}})),
                  "modified_by_file": dict(Counter({p: sum(n for k, n in modified_errors.items() if k[0] == p)
                                                    for p in {k[0] for k in modified_errors}}))}
        encoded_report = json.dumps(report, sort_keys=True, indent=2).encode() + b"\n"
        if len(encoded_report) > 95000:
            raise RuntimeError("Typecheck regression report exceeds bounded evidence limit")
        (release / "typecheck-comparison.json").write_bytes(encoded_report)
        manifest["frontend_tests"]["typecheck"] = {
            "passed": not modified_errors, "baseline_inherited": bool(modified_errors) and not comparison["new_errors"],
            **{k: comparison[k] for k in ("baseline_errors", "modified_errors", "new_errors")},
            "documentation": f"Baseline {BASE_COMMIT}; vue-tsc 3.1.4, TypeScript 5.9.3, pnpm 12.18.0; baseline {comparison['baseline_errors']}, modified {comparison['modified_errors']}, new/increased {comparison['new_errors']}. See typecheck-comparison.json."}
        if comparison["new_errors"]:
            raise RuntimeError("Frontend typecheck regression; see " + str(release / "typecheck-comparison.json"))
        stage("generate", modified_dir, "pnpm generate")
        manifest["frontend_build"] = True
        shutil.copytree(frontend / ".output/public", release / "frontend")
        (release / "backend").mkdir()
        (release / "backend/manifest.py").write_bytes(files["server/src/routes/spa/manifest.py"])
        (release / "branding").mkdir()
        for asset in ("foodie-icon.svg", "foodie-icon-mono.svg", "foodie-logo.svg", "foodie-logo-dark.svg"):
            (release / "branding" / asset).write_bytes(files["branding/" + asset])
        # Only payload files enter this context; no legacy app or private state.
        cmd = ["docker", "build", "--network=none", "--pull=false", "--platform", "linux/amd64",
               "--tag", manifest["image_tag"], "--build-arg", "RELEASE_ID=" + release_id,
               "--build-arg", "SOURCE_SHA256=" + manifest["snapshot_sha256"],
               "--build-arg", "BASE_COMMIT=" + BASE_COMMIT, str(release)]
        subprocess.run(cmd, check=True)
        manifest["built_image_id"] = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", manifest["image_tag"]], text=True).strip()
        write_manifest(release, manifest)
    except BaseException as error:
        manifest["failure"] = {"message": str(error)}
        write_manifest(release, manifest)
        raise
    finally:
        primary_error = sys.exception()
        try:
            cleanup_run(name, run)
        except BaseException as cleanup_error:
            note = "Cleanup failed; run artifacts retained at " + str(run) + ": " + str(cleanup_error)
            (release / "cleanup-failure.json").write_text(json.dumps({"run": str(run), "error": str(cleanup_error)}) + "\n")
            if primary_error is None:
                manifest["failure"] = {"message": note}
                write_manifest(release, manifest)
                raise RuntimeError(note) from cleanup_error
            primary_error.add_note(note)
            print(note, file=sys.stderr)
        finally:
            for sig, handler in old.items():
                signal.signal(sig, handler)
    print(json.dumps({"release_path": str(release), **{k: v for k, v in manifest.items() if k != "files"}}, indent=2))
    return release


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", required=True)
    parser.parse_args()
    build()
