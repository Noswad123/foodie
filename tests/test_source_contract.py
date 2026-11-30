"""Portable backend and exact typecheck-baseline cache guards, all offline."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_identity_release as builder
import source_contract as contract
from test_identity_source_history import SourceFixture


class ContractTests(SourceFixture):
    def test_sanitized_inventory_is_pinned(self):
        path = self.root / "upstream/mealie/sanitized-fixtures.json"
        path.write_text(path.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "Sanitized fixture inventory differs"):
            contract.fixture_inventory(self.root)

    def test_sanitization_provenance_and_exact_paths_required_even_with_repin(self):
        name = "tests/data/html/detroit-style-pepperoni-pizza.html"
        self.pin_test_fixtures({name: "upstream"})
        entry = {"upstream_blob": contract.blob_id(b"upstream"),
                 "sanitized_blob": contract.blob_id(b"sanitized"), "reason": "credential sanitization"}
        valid = {"base_commit": contract.BASE_COMMIT, "files": {name: entry}}
        invalid = [
            {**valid, "base_commit": "0" * 40},
            {**valid, "files": {}},
            {**valid, "files": {**valid["files"], "tests/data/private.zip": entry}},
        ]
        for key, value in (("upstream_blob", "0" * 40), ("sanitized_blob", entry["upstream_blob"]),
                           ("sanitized_blob", "not-a-blob"), ("reason", "")):
            invalid.append({**valid, "files": {name: {**entry, key: value}}})
        for manifest in [valid, *invalid]:
            data = json.dumps(manifest).encode()
            (self.root / "upstream/mealie/sanitized-fixtures.json").write_bytes(data)
            with (patch.object(contract, "SANITIZED_FIXTURES_SHA256", hashlib.sha256(data).hexdigest()),
                  patch.object(contract, "APPROVED_SANITIZATIONS", {name})):
                if manifest is valid:
                    self.assertEqual(contract.fixture_inventory(self.root)["server/" + name],
                                     entry["sanitized_blob"])
                else:
                    with self.assertRaisesRegex(ValueError, "sanitized fixture"):
                        contract.fixture_inventory(self.root)

    def test_sanitized_inventory_symlink_rejected(self):
        path = self.root / "upstream/mealie/sanitized-fixtures.json"
        path.rename(self.root / "override.json")
        path.symlink_to(self.root / "override.json")
        with self.assertRaisesRegex(ValueError, "ordinary sanitized fixture"):
            contract.fixture_inventory(self.root)

    def test_valid_without_git_metadata(self):
        # Validation itself is pure filesystem inspection; no nested or parent Git calls.
        (self.root / ".git").rename(self.root / "saved-git-metadata")
        with patch.object(subprocess, "run", side_effect=AssertionError("must not use Git")):
            contract.validate_source(self.root)

    def test_missing_new_and_modified_backend_files_including_assets(self):
        for name, operation in (("backend.py", "modify"), ("assets/font.ttf", "modify"),
                                ("backend.py", "delete"), ("extra.py", "add"),
                                (".hidden", "add")):
            with self.subTest(name=name, operation=operation):
                path = self.root / "server/src" / name
                old = path.read_bytes() if path.exists() else None
                if operation == "delete":
                    path.unlink()
                else:
                    path.write_text("tampered")
                try:
                    with self.assertRaisesRegex(ValueError, "Backend integrity"):
                        contract.validate_source(self.root)
                finally:
                    if old is None:
                        path.unlink()
                    else:
                        path.write_bytes(old)

    def test_backend_symlink_rejected_even_with_identical_target(self):
        path = self.root / "server/src/backend.py"
        self.write("copy.py", path.read_text())
        path.unlink()
        path.symlink_to(self.root / "copy.py")
        with self.assertRaisesRegex(ValueError, "symlink"):
            contract.validate_source(self.root)

    def test_manifest_may_change_but_must_exist(self):
        self.write("server/src/" + contract.MANIFEST, "identity manifest")
        contract.validate_source(self.root)
        (self.root / "server/src" / contract.MANIFEST).unlink()
        with self.assertRaisesRegex(ValueError, "missing"):
            contract.validate_source(self.root)

    def test_lock_and_semantic_dependency_changes_rejected(self):
        self.write("server/uv.lock", "different lock")
        with self.assertRaisesRegex(ValueError, "uv.lock"):
            contract.validate_source(self.root)
        self.write("server/uv.lock", "original dependency lock")
        project = self.root / "server/pyproject.toml"
        original = project.read_text()
        for changed in (original.replace('version="3.31.0"', 'version="3.32.0"'),
                        original.replace('name="mealie"', 'name="foodie"'),
                        original.replace("dev=[]", 'dev=["new-dependency"]'),
                        original.replace('[dependency-groups]', 'dependencies=["new"]\n[dependency-groups]')):
            project.write_text(changed)
            with self.assertRaisesRegex(ValueError, "project/dependency-groups"):
                contract.validate_source(self.root)

    def test_package_mapping_and_provenance_required(self):
        project = self.root / "server/pyproject.toml"
        project.write_text(project.read_text().replace('mealie="src"', 'foodie="src"'))
        with self.assertRaisesRegex(ValueError, "import package"):
            contract.validate_source(self.root)

    def test_wrong_layout_and_baseline_provenance_rejected(self):
        path = self.root / "upstream/mealie/provenance.json"
        original = json.loads(path.read_text())
        for key, value in (("baseline_commit", "a" * 40), ("source_path", "app/mealie"),
                           ("client_path", "frontend"), ("source_layout", "submodule")):
            with self.subTest(key=key):
                path.write_text(json.dumps({**original, key: value}))
                with self.assertRaisesRegex(ValueError, "provenance"):
                    contract.validate_source(self.root)

    def test_only_interpreter_cache_artifacts_exempt(self):
        self.write("server/src/__pycache__/backend.cpython-314.pyc", "interpreter cache")
        contract.validate_source(self.root)
        self.write("server/src/__pycache__/hidden.py", "not interpreter cache")
        with self.assertRaisesRegex(ValueError, "unexpected"):
            contract.validate_source(self.root)

    def test_test_tooling_and_toml_formatting_changes_allowed(self):
        project = self.root / "server/pyproject.toml"
        project.write_text(project.read_text() + '\n[tool.pytest.ini_options]\ntestpaths=["tests"]\n')
        contract.validate_source(self.root)

    def test_archive_bytes_checked_independently(self):
        files = builder.source_files(self.root)
        files["server/src/backend.py"] = b"snapshot tamper"
        with self.assertRaisesRegex(ValueError, "modified"):
            contract.validate_source(self.root, files=files)

    def test_inventory_edit_cannot_authorize_backend_changes(self):
        self.write("server/src/backend.py", "tampered")
        path = self.root / "upstream/mealie/backend-baseline.json"
        baseline = json.loads(path.read_text())
        baseline["files"]["backend.py"] = contract.blob_id(b"tampered")
        path.write_text(json.dumps(baseline))
        with self.assertRaisesRegex(ValueError, "pinned guard data"):
            contract.validate_source(self.root)

    def test_fixture_inventory_edit_cannot_authorize_private_data(self):
        self.pin_test_fixtures({"tests/data/__init__.py": "canonical"})
        path = self.root / "upstream/mealie/test-fixtures.json"
        inventory = json.loads(path.read_text())
        inventory["files"]["tests/data/private.zip"] = contract.blob_id(b"private")
        path.write_text(json.dumps(inventory))
        with self.assertRaisesRegex(ValueError, "fixture inventory differs"):
            contract.fixture_inventory(self.root)

    def test_fixture_snapshot_bytes_must_match_and_cannot_gain_private_files(self):
        self.pin_test_fixtures({"tests/data/__init__.py": "canonical"})
        original = builder.source_files(self.root)
        for changed in ({**original, "server/tests/data/__init__.py": b"modified"},
                        {**original, "server/tests/data/private.zip": b"private"}):
            with self.assertRaisesRegex(ValueError, "fixture integrity"):
                contract.fixture_inventory(self.root, changed)

    def test_backend_behavior_contract_is_independent_of_archive_fixture_inventory(self):
        (self.root / "upstream/mealie/test-fixtures.json").unlink()
        contract.validate_source(self.root)
        with self.assertRaisesRegex(ValueError, "fixture inventory"):
            builder.source_files(self.root)

    def test_baseline_cache_fetches_exact_public_commit_and_verifies(self):
        packages = self.root / "cache"
        packages.mkdir()
        temporary = self.root / "tmp"
        temporary.mkdir()
        with (patch.object(builder.subprocess, "run", side_effect=[
                subprocess.CompletedProcess([], 0), subprocess.CompletedProcess([], 1, ""),
                subprocess.CompletedProcess([], 0)]) as run,
              patch.object(builder.subprocess, "check_output", side_effect=[
                  builder.BASE_COMMIT + "\n", builder.BASE_COMMIT + "\n", b"archive"]) as output):
            self.assertEqual(builder.baseline_archive(packages, temporary), b"archive")
        fetch = run.call_args_list[-1].args[0]
        self.assertEqual(fetch[-5:], ["fetch", "--depth=1", "--no-tags", contract.BASE_URL, builder.BASE_COMMIT])
        self.assertEqual(run.call_args_list[-1].kwargs["env"]["TMPDIR"], str(temporary))
        self.assertTrue(all(str(self.root / ".git") not in str(call) for call in run.call_args_list))
        self.assertIn("frontend", output.call_args.args[0])
        self.assertIn("mealie/repos/seed/resources/units/locales", output.call_args.args[0])

    def test_cache_mismatch_rejected_before_archive(self):
        packages = self.root / "cache"
        packages.mkdir()
        with (patch.object(builder.subprocess, "run", side_effect=[
                subprocess.CompletedProcess([], 0), subprocess.CompletedProcess([], 0, builder.BASE_COMMIT)]),
              patch.object(builder.subprocess, "check_output", return_value="wrong\n") as output):
            with self.assertRaisesRegex(ValueError, "baseline commit mismatch"):
                builder.baseline_archive(packages, self.root)
        self.assertEqual(output.call_count, 1)

    def test_valid_cache_needs_no_fetch(self):
        packages = self.root / "cache"
        packages.mkdir()
        (packages / ("mealie-baseline-" + builder.BASE_COMMIT + ".git")).mkdir()
        with (patch.object(builder.subprocess, "run", return_value=subprocess.CompletedProcess(
                [], 0, builder.BASE_COMMIT + "\n")) as run,
              patch.object(builder.subprocess, "check_output", side_effect=[
                  builder.BASE_COMMIT + "\n", builder.BASE_COMMIT + "\n", b"archive"])):
            self.assertEqual(builder.baseline_archive(packages, self.root), b"archive")
        self.assertEqual(run.call_count, 1)


class ImportedBaselineTests(unittest.TestCase):
    def test_real_backend_matches_portable_original_inventory(self):
        root = Path(__file__).resolve().parents[1]
        contract.validate_source(root)
        baseline = json.loads((root / "upstream/mealie/backend-baseline.json").read_text())
        self.assertEqual(len(baseline["files"]), 639)
        self.assertIn("assets/fonts/OFL.txt", baseline["files"])
        self.assertIn("services/email/templates/default.html", baseline["files"])


if __name__ == "__main__":
    unittest.main()
