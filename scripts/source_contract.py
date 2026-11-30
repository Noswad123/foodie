"""Portable integrity contract for the imported Mealie backend.

backend-baseline.json is generated from the immutable upstream Git tree, not
from the migrated worktree. Runtime validation needs no upstream Git database.
"""
import hashlib
import json
from pathlib import Path
import re
import tomllib

BASE_COMMIT = "c87f20d1293b6e7732afe1b25d07ed79152b75a8"
BASE_URL = "https://github.com/mealie-recipes/mealie.git"
BASELINE_SHA256 = "eaf5d81b00b941b25c5f364682a7cd9f6ee27811d73ed5accdb4b4064b63271d"
TEST_FIXTURES_SHA256 = "f2ba181249cd3dd354c93106fd67c17abf1477854a797ee7f5759d8880578635"
SANITIZED_FIXTURES_SHA256 = "0ab009297224b174a82fac0f5277b338d510f7198d2abbb0f917b41b9793fe69"
APPROVED_SANITIZATIONS = {
    "tests/data/html/detroit-style-pepperoni-pizza.html",
    "tests/data/html/nutty-umami-noodles-with-scallion-brown-butter-and-snow-peas-recipe.html",
}
MANIFEST = "routes/spa/manifest.py"


def blob_id(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def fixture_inventory(root: Path, files=None):
    """Authorize upstream fixtures plus exactly two pinned credential sanitizations.

    Backend behavior validation is independent of this archive-only contract.
    The original inventory remains immutable; overrides explicitly record provenance.
    Snapshot bytes must match the merged inventory exactly.
    """
    name = "upstream/mealie/test-fixtures.json"
    path = root / name
    if not path.is_file() or any(p.is_symlink() for p in (path, *path.parents)
                                 if p != root and p.is_relative_to(root)):
        raise ValueError("Missing ordinary test fixture inventory")
    data = path.read_bytes() if files is None else files[name]
    if hashlib.sha256(data).hexdigest() != TEST_FIXTURES_SHA256:
        raise ValueError("Test fixture inventory differs from pinned guard data")
    inventory = json.loads(data)
    if inventory["base_commit"] != BASE_COMMIT:
        raise ValueError("Test fixture baseline commit mismatch")
    expected = {"server/" + name: blob for name, blob in inventory["files"].items()}
    name = "upstream/mealie/sanitized-fixtures.json"
    path = root / name
    if not path.is_file() or any(p.is_symlink() for p in (path, *path.parents)
                                 if p != root and p.is_relative_to(root)):
        raise ValueError("Missing ordinary sanitized fixture inventory")
    data = path.read_bytes() if files is None else files[name]
    if hashlib.sha256(data).hexdigest() != SANITIZED_FIXTURES_SHA256:
        raise ValueError("Sanitized fixture inventory differs from pinned guard data")
    overrides = json.loads(data)
    if (set(overrides) != {"base_commit", "files"} or overrides["base_commit"] != BASE_COMMIT
            or set(overrides["files"]) != APPROVED_SANITIZATIONS):
        raise ValueError("Invalid sanitized fixture baseline or approved paths")
    for name, entry in overrides["files"].items():
        if (set(entry) != {"upstream_blob", "sanitized_blob", "reason"}
                or entry["upstream_blob"] != inventory["files"].get(name)
                or not isinstance(entry["sanitized_blob"], str)
                or not re.fullmatch(r"[0-9a-f]{40}", entry["sanitized_blob"])
                or entry["sanitized_blob"] == entry["upstream_blob"]
                or not isinstance(entry["reason"], str) or not entry["reason"].strip()):
            raise ValueError("Invalid sanitized fixture provenance or blob")
        expected["server/" + name] = entry["sanitized_blob"]
    if files is not None:
        actual = {name: blob_id(data) for name, data in files.items() if name.startswith("server/tests/data/")}
        if actual != expected:
            raise ValueError("Test fixture integrity failed: missing, unexpected or modified canonical fixture")
    return expected


def validate_source(root: Path, files=None):
    """Reject backend drift, except the explicitly allowed PWA manifest patch."""
    def read(name):
        path = root / name
        if not path.is_file() or any(p.is_symlink() for p in (path, *path.parents)
                                     if p != root and p.is_relative_to(root)):
            raise ValueError("Missing ordinary source input: " + name)
        return files[name] if files is not None else path.read_bytes()

    provenance = json.loads(read("upstream/mealie/provenance.json"))
    expected = {"baseline_commit": BASE_COMMIT, "baseline_tag": "v3.31.0",
                "upstream_url": BASE_URL, "source_layout": "single-repository",
                "source_path": "server/src", "client_path": "client",
                "license_path": "upstream/mealie/LICENSE"}
    if any(provenance.get(key) != value for key, value in expected.items()):
        raise ValueError("Source provenance does not match the pinned single-repository layout")
    baseline_data = read("upstream/mealie/backend-baseline.json")
    if hashlib.sha256(baseline_data).hexdigest() != BASELINE_SHA256:
        raise ValueError("Backend baseline inventory differs from pinned guard data")
    baseline = json.loads(baseline_data)
    if baseline["base_commit"] != BASE_COMMIT or MANIFEST not in baseline["files"]:
        raise ValueError("Invalid backend baseline inventory")
    source = root / "server/src"
    for directory in (root / "client", root / "server", source, root / "upstream", root / "upstream/mealie"):
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Source layout requires ordinary directories: " + str(directory))
    actual = {}
    for path in source.rglob("*"):
        relative = path.relative_to(source).as_posix()
        # Interpreter caches are not source and must never enter an archive.
        if ("__pycache__" in path.relative_to(source).parts and not path.is_symlink()
                and (path.is_dir() or path.suffix == ".pyc")):
            continue
        if path.is_symlink():
            raise ValueError("Backend source symlink is not allowed: " + relative)
        if path.is_file():
            actual[relative] = blob_id(path.read_bytes())
        elif not path.is_dir():
            raise ValueError("Unexpected backend source entry: " + relative)
    if files is not None:
        actual = {name.removeprefix("server/src/"): blob_id(data)
                  for name, data in files.items() if name.startswith("server/src/")}
    missing = set(baseline["files"]) - actual.keys()
    added = actual.keys() - baseline["files"].keys()
    changed = {name for name in actual.keys() & baseline["files"].keys()
               if actual[name] != baseline["files"][name] and name != MANIFEST}
    if missing or added or changed:
        raise ValueError("Backend integrity failed: " + json.dumps(
            {"missing": sorted(missing), "unexpected": sorted(added), "modified": sorted(changed)}))
    lock = root / "server/uv.lock"
    project_path = root / "server/pyproject.toml"
    if lock.is_symlink() or project_path.is_symlink():
        raise ValueError("Backend dependency files must not be symlinks")
    if blob_id(read("server/uv.lock")) != baseline["uv_lock_blob"]:
        raise ValueError("Backend uv.lock differs from immutable baseline")
    project = tomllib.loads(read("server/pyproject.toml").decode())
    if any(project.get(section) != baseline[section] for section in ("project", "dependency-groups")):
        raise ValueError("Backend project/dependency-groups differ from immutable baseline")
    if project["project"]["name"] != "mealie" or project["project"]["version"] != "3.31.0":
        raise ValueError("Backend distribution name/version must remain mealie 3.31.0")
    setuptools = project.get("tool", {}).get("setuptools", {})
    if setuptools.get("package-dir") != {"mealie": "src"}:
        raise ValueError("Backend import package must remain mealie mapped to server/src")
    for name in ("client/package.json", "client/pnpm-lock.yaml", "server/docker/Dockerfile",
                 "upstream/mealie/LICENSE"):
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing ordinary source input: " + name)
    return provenance
