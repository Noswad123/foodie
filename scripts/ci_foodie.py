#!/usr/bin/env python3
"""GitHub Actions adapter for offline checks and immutable identity handoffs.

No cloud operations are performed here. Production still uses release_foodie.py.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ".github/workflows/ci.yml"
MODULES = (
    "test_branding", "test_brand_gallery", "test_foodie_paths",
    "test_save_mealie_token", "test_fixture_security", "test_source_contract",
    "test_build_foodie", "test_dev_foodie", "test_release_foodie",
    "test_identity_release", "test_identity_source_history", "test_identity_rollout",
    "test_package_identity_release", "test_server_layout.ServerLayoutTests",
    "test_docker_context.DockerContextPolicyTests", "test_ci_foodie",
)


def write_actions_file(variable, values):
    lines = []
    for key, value in values.items():
        value = str(value)
        if "\n" in value or "\r" in value:
            raise ValueError("Multiline Actions values are not supported")
        lines.append(f"{key}={value}\n")
    with Path(os.environ[variable]).open("a") as stream:
        stream.writelines(lines)


def owner():
    return {key: os.environ[key] for key in
            ("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_JOB")}


def runs_directory():
    return Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "agent-test-runs"


def prepare():
    # Verify backing storage before creating any potentially large test/build data.
    from build_identity_release import disk_directory
    runs = runs_directory()
    disk_directory(runs)
    identity = owner()
    run = Path(tempfile.mkdtemp(prefix="foodie-ci-", dir=runs))
    try:
        (run / ".owner.json").write_text(json.dumps(identity))
        for name in ("tmp", "artifact", "state"):
            (run / name).mkdir(mode=0o700)
        write_actions_file("GITHUB_ENV", {
            "FOODIE_CI_ROOT": run, "TMPDIR": run / "tmp",
            "FOODIE_STATE_DIR": run / "state",
            "PYTHONDONTWRITEBYTECODE": "1",
        })
    except BaseException:
        shutil.rmtree(run)
        raise


def cleanup():
    run = Path(os.environ["FOODIE_CI_ROOT"])
    if (not run.is_absolute() or run.is_symlink() or run.resolve() != run
            or run.parent != runs_directory().resolve() or not run.name.startswith("foodie-ci-")):
        raise ValueError("Refusing cleanup outside this job's owned run")
    if json.loads((run / ".owner.json").read_text()) != owner():
        raise ValueError("CI run ownership differs; refusing cleanup")
    shutil.rmtree(run)


def checks():
    environment = {**os.environ, "PYTHONPATH": str(ROOT / "tests"),
                   "PYTHONDONTWRITEBYTECODE": "1"}
    subprocess.run([sys.executable, "-B", "-W", "error::ResourceWarning", "-m", "unittest",
                    "-v", *MODULES], cwd=ROOT, env=environment, check=True)
    for args in ([], ["--revision", "HEAD"]):
        subprocess.run([sys.executable, "-B", "scripts/check_secrets.py", *args],
                       cwd=ROOT, env=environment, check=True)


def build():
    from build_identity_release import BASE_IMAGE, build as build_release
    from package_identity_release import package
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        raise ValueError("CI releases require a clean checkout")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if head != os.environ["GITHUB_SHA"]:
        raise ValueError("Checkout differs from the workflow revision")
    # The workstation builder intentionally requires a cached backend image.
    subprocess.run(["docker", "pull", "--platform", "linux/amd64", BASE_IMAGE], check=True)
    release = build_release()
    manifest = json.loads((release / "manifest.json").read_text())
    if manifest["source_commit"] != head or manifest["uncommitted"]:
        raise ValueError("Release provenance differs from the clean CI checkout")
    result = package(release)
    archive = Path(result["archive"])
    output = Path(os.environ["FOODIE_CI_ROOT"]) / "artifact"
    shutil.copyfile(archive, output / archive.name)
    metadata = {**result, "archive": archive.name, "schema": 1,
                "repository": os.environ["GITHUB_REPOSITORY"], "source_sha": head,
                "run_id": os.environ["GITHUB_RUN_ID"],
                "run_attempt": os.environ["GITHUB_RUN_ATTEMPT"]}
    (output / "release.json").write_text(json.dumps(metadata, indent=2) + "\n")
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
        summary.write(f"## Identity release\n\nCommit: `{head}`\n\n"
                      f"Release: `{result['release_id']}`\n\n"
                      f"Outer handoff SHA-256: `{result['sha256']}`\n\n"
                      "Promote this artifact without rebuilding; production approval and a fresh "
                      "off-VM backup are still required.\n")


def validate_source_run(run, run_id, repository):
    if (not re.fullmatch(r"[1-9][0-9]*", run_id) or str(run.get("id")) != run_id
            or run.get("path") != WORKFLOW or run.get("event") != "push"
            or run.get("head_branch") != "main" or run.get("status") != "completed"
            or run.get("conclusion") != "success"
            or run.get("repository", {}).get("full_name") != repository
            or run.get("head_repository", {}).get("full_name") != repository
            or not re.fullmatch(r"[0-9a-f]{40}", run.get("head_sha", ""))
            or type(run.get("run_attempt")) is not int or run["run_attempt"] < 1):
        raise ValueError("Select a successful push-to-main run of Foodie CI in this repository")
    return {"run_id": run_id, "run_attempt": str(run["run_attempt"]),
            "source_sha": run["head_sha"],
            "artifact_name": f"foodie-identity-{run_id}-{run['run_attempt']}"}


def source_run(run_id):
    if not re.fullmatch(r"[1-9][0-9]*", run_id):
        raise ValueError("Run ID must be a positive integer")
    repository = os.environ["GITHUB_REPOSITORY"]
    result = subprocess.check_output(["gh", "api", f"repos/{repository}/actions/runs/{run_id}"], text=True)
    write_actions_file("GITHUB_OUTPUT", validate_source_run(json.loads(result), run_id, repository))


def verify_artifact(directory, repository, run_id, run_attempt, source_sha):
    from release_foodie import verify_archive
    directory = Path(directory)
    metadata_path = directory / "release.json"
    if metadata_path.is_symlink() or metadata_path.stat().st_size > 8192:
        raise ValueError("Invalid release metadata")
    metadata = json.loads(metadata_path.read_text())
    if (not isinstance(metadata, dict) or type(metadata.get("schema")) is not int
            or type(metadata.get("bytes")) is not int or not isinstance(metadata.get("sha256"), str)):
        raise ValueError("Invalid release metadata types")
    expected = {"schema": 1, "repository": repository, "run_id": run_id,
                "run_attempt": run_attempt, "source_sha": source_sha}
    if any(metadata.get(key) != value for key, value in expected.items()):
        raise ValueError("Artifact provenance does not match the selected CI run")
    name = metadata.get("archive", "")
    if not isinstance(name, str) or not re.fullmatch(r"foodie-identity-[0-9a-f]{20}\.tar\.gz", name):
        raise ValueError("Invalid handoff filename")
    if {path.name for path in directory.iterdir()} != {"release.json", name}:
        raise ValueError("Unexpected files in release artifact")
    archive = directory / name
    release_id = verify_archive(archive, metadata["sha256"])
    if (metadata.get("release_id") != release_id or metadata.get("image") != "foodie:" + release_id
            or metadata.get("bytes") != archive.stat().st_size):
        raise ValueError("Handoff identity or size differs from metadata")
    return {"archive": str(archive), "sha256": metadata["sha256"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "cleanup", "checks", "build", "verify"):
        commands.add_parser(name)
    commands.add_parser("source-run").add_argument("run_id")
    args = parser.parse_args()
    if args.command == "source-run":
        source_run(args.run_id)
    elif args.command == "verify":
        result = verify_artifact(Path(os.environ["FOODIE_CI_ROOT"]) / "artifact",
                                 os.environ["GITHUB_REPOSITORY"], os.environ["SOURCE_RUN_ID"],
                                 os.environ["SOURCE_RUN_ATTEMPT"], os.environ["SOURCE_SHA"])
        write_actions_file("GITHUB_OUTPUT", result)
    else:
        globals()[args.command]()


if __name__ == "__main__":
    main()
