"""Offline CI provenance and owned-storage checks; never build or contact GitHub."""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import ci_foodie as ci


REPOSITORY = "example/foodie"
RUN_ID = "12345"
ATTEMPT = "2"
SHA = "a" * 40
RELEASE_ID = "identity-" + "b" * 20


def successful_run():
    return {"id": int(RUN_ID), "run_attempt": int(ATTEMPT),
            "path": ".github/workflows/ci.yml", "event": "push",
            "head_branch": "main", "status": "completed", "conclusion": "success",
            "repository": {"full_name": REPOSITORY},
            "head_repository": {"full_name": REPOSITORY}, "head_sha": SHA}


class SourceValidationTests(unittest.TestCase):
    def test_successful_same_repository_push_maps_artifact_identity(self):
        self.assertEqual(ci.validate_source_run(successful_run(), RUN_ID, REPOSITORY), {
            "run_id": RUN_ID, "run_attempt": ATTEMPT, "source_sha": SHA,
            "artifact_name": "foodie-identity-12345-2",
        })

    def test_rejects_untrusted_or_unsuccessful_runs(self):
        cases = {
            "event": ("pull_request", "workflow_dispatch"),
            "repository": ({"full_name": "foreign/foodie"}, {}),
            "head_repository": ({"full_name": "foreign/foodie"}, {}),
            "path": (".github/workflows/deploy.yml", ".github/workflows/ci.yml@main"),
            "head_branch": ("feature", "Main"),
            "status": ("in_progress", "queued"),
            "conclusion": ("failure", "cancelled", None),
            "id": (12346, None),
            "run_attempt": (0, -1, "2", True, None),
            "head_sha": ("a" * 39, "a" * 41, "A" * 40, "g" * 40, ""),
        }
        for field, values in cases.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    run = {**successful_run(), field: value}
                    with self.assertRaises(ValueError):
                        ci.validate_source_run(run, RUN_ID, REPOSITORY)

    def test_rejects_missing_required_fields(self):
        for field in successful_run():
            with self.subTest(field=field):
                run = successful_run()
                del run[field]
                with self.assertRaises(ValueError):
                    ci.validate_source_run(run, RUN_ID, REPOSITORY)

    def test_invalid_requested_ids_never_invoke_subprocess(self):
        with patch.object(ci.subprocess, "check_output") as command:
            for run_id in ("", "0", "-1", "01", "1.0", " 1", "1\n", "1;echo bad"):
                with self.subTest(run_id=run_id), self.assertRaises(ValueError):
                    ci.source_run(run_id)
                with self.subTest(validation_id=run_id), self.assertRaises(ValueError):
                    ci.validate_source_run(successful_run(), run_id, REPOSITORY)
            command.assert_not_called()


class TemporaryFilesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="foodie-ci-test-", dir=os.environ["TMPDIR"])
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()


class BuildTests(TemporaryFilesTests):
    def setUp(self):
        super().setUp()
        self.artifact = self.root / "artifact"
        self.artifact.mkdir()
        self.state = self.root / "state"
        self.release = self.state / "releases" / RELEASE_ID
        self.release.mkdir(parents=True)
        self.manifest = self.release / "manifest.json"
        self.manifest.write_text(json.dumps({"source_commit": SHA, "uncommitted": False}))
        self.archive = self.release.parent / ("foodie-" + RELEASE_ID + ".tar.gz")
        self.archive.write_bytes(b"already packaged handoff\x00\xff")
        self.result = {
            "archive": str(self.archive),
            "sha256": hashlib.sha256(self.archive.read_bytes()).hexdigest(),
            "bytes": self.archive.stat().st_size,
            "release_id": RELEASE_ID, "image": "foodie:" + RELEASE_ID,
        }
        self.summary = self.root / "summary"
        self.enterContext(patch.dict(os.environ, {
            "FOODIE_CI_ROOT": str(self.root), "FOODIE_STATE_DIR": str(self.state),
            "GITHUB_STEP_SUMMARY": str(self.summary), "GITHUB_SHA": SHA,
            "GITHUB_REPOSITORY": REPOSITORY, "GITHUB_RUN_ID": RUN_ID,
            "GITHUB_RUN_ATTEMPT": ATTEMPT,
        }))
        self.git = self.enterContext(patch.object(
            ci.subprocess, "check_output", side_effect=[b"", SHA + "\n"]))
        self.docker = self.enterContext(patch.object(ci.subprocess, "run"))
        self.builder = self.enterContext(patch("build_identity_release.build", return_value=self.release))
        self.packager = self.enterContext(patch("package_identity_release.package", return_value=self.result))
        self.stages = Mock()
        self.stages.attach_mock(self.docker, "pull")
        self.stages.attach_mock(self.builder, "build")
        self.stages.attach_mock(self.packager, "package")

    def test_dirty_checkout_fails_before_docker_or_build(self):
        self.git.side_effect = [b" M tracked-file\n"]
        with self.assertRaisesRegex(ValueError, "clean checkout"):
            ci.build()
        self.git.assert_called_once_with(["git", "status", "--porcelain"], cwd=ci.ROOT)
        self.assertEqual(self.stages.mock_calls, [])
        self.assertEqual(list(self.artifact.iterdir()), [])

    def test_mismatched_workflow_sha_fails_before_docker_or_build(self):
        self.git.side_effect = [b"", "c" * 40 + "\n"]
        with self.assertRaisesRegex(ValueError, "workflow revision"):
            ci.build()
        self.assertEqual(self.git.call_args_list, [
            call(["git", "status", "--porcelain"], cwd=ci.ROOT),
            call(["git", "rev-parse", "HEAD"], cwd=ci.ROOT, text=True),
        ])
        self.assertEqual(self.stages.mock_calls, [])
        self.assertEqual(list(self.artifact.iterdir()), [])

    def test_cold_pull_precedes_noisy_build_and_exact_handoff_publication(self):
        from build_identity_release import BASE_IMAGE

        def noisy_build():
            print("builder progress: not JSON\n{unfinished")
            return self.release

        def noisy_package(release):
            print("packager progress: not JSON\n[unfinished")
            return self.result

        self.builder.side_effect = noisy_build
        self.packager.side_effect = noisy_package
        output = io.StringIO()
        self.summary.write_text("Previous summary\n")
        with contextlib.redirect_stdout(output):
            ci.build()
        self.assertIn("builder progress", output.getvalue())
        self.assertIn("packager progress", output.getvalue())
        self.assertRegex(BASE_IMAGE, r"@sha256:[0-9a-f]{64}$")
        self.assertEqual(self.stages.mock_calls, [
            call.pull(["docker", "pull", "--platform", "linux/amd64", BASE_IMAGE], check=True),
            call.build(), call.package(self.release),
        ])
        copied = self.artifact / self.archive.name
        self.assertEqual(copied.read_bytes(), self.archive.read_bytes())
        self.assertEqual(hashlib.sha256(copied.read_bytes()).hexdigest(), self.result["sha256"])
        self.assertEqual({path.name for path in self.artifact.iterdir()},
                         {self.archive.name, "release.json"})
        self.assertEqual(json.loads((self.artifact / "release.json").read_text()), {
            **self.result, "archive": self.archive.name, "schema": 1,
            "source_sha": SHA, "run_id": RUN_ID, "run_attempt": ATTEMPT,
            "repository": REPOSITORY,
        })
        self.assertEqual(self.summary.read_text(),
                         "Previous summary\n## Identity release\n\nCommit: `" + SHA + "`\n\n"
                         "Release: `" + RELEASE_ID + "`\n\nOuter handoff SHA-256: `" +
                         self.result["sha256"] + "`\n\nPromote this artifact without rebuilding; "
                         "production approval and a fresh off-VM backup are still required.\n")

    def test_wrong_manifest_source_or_dirty_manifest_blocks_packaging(self):
        for source, dirty in (("c" * 40, False), (SHA, True)):
            with self.subTest(source=source, dirty=dirty):
                self.git.side_effect = [b"", SHA + "\n"]
                self.manifest.write_text(json.dumps({"source_commit": source, "uncommitted": dirty}))
                with self.assertRaisesRegex(ValueError, "Release provenance"):
                    ci.build()
                self.packager.assert_not_called()
                self.assertEqual(list(self.artifact.iterdir()), [])
                self.assertFalse(self.summary.exists())

    def test_builder_failure_leaves_no_promotable_handoff(self):
        self.builder.side_effect = RuntimeError("builder failed")
        with self.assertRaisesRegex(RuntimeError, "builder failed"):
            ci.build()
        self.builder.assert_called_once_with()
        self.packager.assert_not_called()
        self.assertEqual(list(self.artifact.iterdir()), [])
        self.assertFalse(self.summary.exists())

    def test_packager_failure_leaves_no_promotable_handoff(self):
        self.packager.side_effect = RuntimeError("packager failed")
        with self.assertRaisesRegex(RuntimeError, "packager failed"):
            ci.build()
        self.builder.assert_called_once_with()
        self.packager.assert_called_once_with(self.release)
        self.assertEqual(list(self.artifact.iterdir()), [])
        self.assertFalse(self.summary.exists())


class SourceOutputTests(TemporaryFilesTests):
    def test_github_api_response_maps_to_actions_outputs(self):
        output = self.root / "output"
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": REPOSITORY,
                                     "GITHUB_OUTPUT": str(output)}), \
                patch.object(ci.subprocess, "check_output",
                             return_value=json.dumps(successful_run())) as command:
            ci.source_run(RUN_ID)
        command.assert_called_once_with(
            ["gh", "api", "repos/example/foodie/actions/runs/12345"], text=True)
        self.assertEqual(output.read_text(),
                         "run_id=12345\nrun_attempt=2\nsource_sha=" + SHA + "\n"
                         "artifact_name=foodie-identity-12345-2\n")

    def test_rejected_api_run_does_not_write_outputs(self):
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": REPOSITORY}), \
                patch.object(ci.subprocess, "check_output", return_value=json.dumps(
                    {**successful_run(), "event": "pull_request"})), \
                patch.object(ci, "write_actions_file") as write:
            with self.assertRaises(ValueError):
                ci.source_run(RUN_ID)
            write.assert_not_called()

    def test_multiline_values_are_rejected_without_partial_output(self):
        output = self.root / "output"
        output.write_text("existing=value\n")
        with patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}):
            for value in ("bad\nINJECTED=value", "bad\rINJECTED=value"):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    ci.write_actions_file("GITHUB_OUTPUT", {"safe": "value", "unsafe": value})
                self.assertEqual(output.read_text(), "existing=value\n")


class ArtifactTests(TemporaryFilesTests):
    def setUp(self):
        super().setUp()
        self.artifact = self.root / "artifact"
        self.artifact.mkdir()
        self.archive = self.artifact / ("foodie-" + RELEASE_ID + ".tar.gz")
        # The outer verifier checks filename/hash, not archive contents.
        self.archive.write_bytes(b"tiny handoff fixture")
        self.metadata_path = self.artifact / "release.json"
        self.metadata = {
            "schema": 1, "repository": REPOSITORY, "run_id": RUN_ID,
            "run_attempt": ATTEMPT, "source_sha": SHA, "archive": self.archive.name,
            "sha256": hashlib.sha256(self.archive.read_bytes()).hexdigest(),
            "release_id": RELEASE_ID, "image": "foodie:" + RELEASE_ID,
            "bytes": self.archive.stat().st_size,
        }
        self.metadata_path.write_text(json.dumps(self.metadata))

    def verify(self):
        return ci.verify_artifact(self.artifact, REPOSITORY, RUN_ID, ATTEMPT, SHA)

    def test_valid_artifact_returns_exact_archive_and_checksum(self):
        self.assertEqual(self.verify(), {"archive": str(self.archive),
                                        "sha256": self.metadata["sha256"]})

    def test_rejects_metadata_mismatches(self):
        cases = {
            "schema": 2, "repository": "foreign/foodie", "run_id": "12346",
            "run_attempt": "1", "source_sha": "c" * 40,
            "sha256": "0" * 64, "bytes": self.metadata["bytes"] + 1,
            "release_id": "identity-" + "c" * 20, "image": "foreign:" + RELEASE_ID,
            "archive": "../" + self.archive.name,
        }
        for key, value in cases.items():
            with self.subTest(key=key):
                self.metadata_path.write_text(json.dumps({**self.metadata, key: value}))
                with self.assertRaises(ValueError):
                    self.verify()

    def test_rejects_tampered_archive_bytes(self):
        data = self.archive.read_bytes()
        self.archive.write_bytes(b"X" + data[1:])
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.verify()

    def test_rejects_boolean_schema_or_size_and_nonstring_checksum(self):
        # A one-byte handoff makes True == size, so equality alone cannot reject it.
        self.archive.write_bytes(b"x")
        self.metadata.update(bytes=1, sha256=hashlib.sha256(b"x").hexdigest())
        for key, value in (("schema", True), ("bytes", True), ("bytes", False),
                           ("sha256", None), ("sha256", 123), ("sha256", True),
                           ("sha256", []), ("sha256", {})):
            with self.subTest(key=key, value=value):
                self.metadata_path.write_text(json.dumps({**self.metadata, key: value}))
                with self.assertRaisesRegex(ValueError, "metadata types"):
                    self.verify()

    def test_rejects_extra_files(self):
        (self.artifact / "unexpected").write_text("extra")
        with self.assertRaisesRegex(ValueError, "Unexpected files"):
            self.verify()

    def test_rejects_symlinked_metadata_and_archive(self):
        for path in (self.metadata_path, self.archive):
            with self.subTest(path=path.name):
                target = self.root / path.name
                path.rename(target)
                path.symlink_to(target)
                try:
                    with self.assertRaises(ValueError):
                        self.verify()
                finally:
                    path.unlink()
                    target.rename(path)


class StorageTests(TemporaryFilesTests):
    def setUp(self):
        super().setUp()
        self.runs = self.root / "cache" / "agent-test-runs"
        self.runs.mkdir(parents=True)
        self.env_file = self.root / "env"
        self.identity = {"GITHUB_REPOSITORY": REPOSITORY, "GITHUB_RUN_ID": RUN_ID,
                         "GITHUB_RUN_ATTEMPT": ATTEMPT, "GITHUB_JOB": "checks"}
        self.enterContext(patch.dict(os.environ, {
            **self.identity, "GITHUB_ENV": str(self.env_file),
            "GITHUB_OUTPUT": str(self.root / "output"),
        }))
        self.enterContext(patch.object(ci, "runs_directory", return_value=self.runs))
        self.disk = self.enterContext(patch("build_identity_release.disk_directory"))

    def prepare(self):
        ci.prepare()
        values = dict(line.split("=", 1) for line in self.env_file.read_text().splitlines())
        return Path(values["FOODIE_CI_ROOT"]), values

    def test_prepare_and_cleanup_only_owned_storage(self):
        run, values = self.prepare()
        self.disk.assert_called_once_with(self.runs)
        self.assertEqual(run.parent, self.runs)
        self.assertTrue(run.name.startswith("foodie-ci-"))
        self.assertEqual(json.loads((run / ".owner.json").read_text()), self.identity)
        self.assertEqual(values, {"FOODIE_CI_ROOT": str(run), "TMPDIR": str(run / "tmp"),
                                  "FOODIE_STATE_DIR": str(run / "state"),
                                  "PYTHONDONTWRITEBYTECODE": "1"})
        for name in ("tmp", "artifact", "state"):
            self.assertTrue((run / name).is_dir())
            self.assertEqual((run / name).stat().st_mode & 0o777, 0o700)
        neighbor = self.runs / "unrelated"
        neighbor.mkdir()
        with patch.dict(os.environ, {"FOODIE_CI_ROOT": str(run)}):
            ci.cleanup()
        self.assertFalse(run.exists())
        self.assertTrue(neighbor.is_dir())

    def test_prepare_output_failure_removes_new_run(self):
        with patch.object(ci, "write_actions_file", side_effect=OSError("output failed")):
            with self.assertRaisesRegex(OSError, "output failed"):
                ci.prepare()
        self.assertEqual(list(self.runs.iterdir()), [])

    def test_cleanup_rejects_outside_root(self):
        outside = self.root / "foodie-ci-outside"
        outside.mkdir()
        (outside / ".owner.json").write_text(json.dumps(self.identity))
        with patch.dict(os.environ, {"FOODIE_CI_ROOT": str(outside)}):
            with self.assertRaisesRegex(ValueError, "outside"):
                ci.cleanup()
        self.assertTrue(outside.is_dir())

    def test_cleanup_rejects_foreign_owner_marker(self):
        run, _ = self.prepare()
        for key in self.identity:
            with self.subTest(key=key):
                (run / ".owner.json").write_text(json.dumps({**self.identity, key: "foreign"}))
                with patch.dict(os.environ, {"FOODIE_CI_ROOT": str(run)}):
                    with self.assertRaisesRegex(ValueError, "ownership"):
                        ci.cleanup()
                self.assertTrue(run.is_dir())


if __name__ == "__main__":
    unittest.main()
