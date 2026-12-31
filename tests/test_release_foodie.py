"""Offline workstation/remote handoff checks; never contact Google Cloud."""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import release_foodie as release


RID = "identity-" + "a" * 20
UNIT = "foodie-identity-" + "b" * 32


class ReleaseWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="foodie-release-cli-", dir=os.environ["TMPDIR"])
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.archive = self.root / ("foodie-" + RID + ".tar.gz")
        self.make_archive()

    def make_archive(self, malicious=None):
        with tarfile.open(self.archive, "w:gz") as archive:
            for name, data in (("manifest.json", json.dumps({"release_id": RID}).encode()),
                               ("rollout.py", b"# not executed by tests\n")):
                info = tarfile.TarInfo(name)
                info.size, info.mtime = len(data), 1700000000
                archive.addfile(info, io.BytesIO(data))
            if malicious:
                archive.addfile(malicious)
        self.sha = hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def test_hash_filename_and_missing_sdk_fail_before_network(self):
        self.assertEqual(release.verify_archive(self.archive, self.sha), RID)
        for expected in ("x", "0" * 64):
            with patch.object(release.subprocess, "run") as run:
                with self.assertRaises(ValueError):
                    release.deploy(self.archive, expected)
                run.assert_not_called()
        with patch.object(release.shutil, "which", return_value=None), patch.object(release.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "gcloud"):
                release.deploy(self.archive, self.sha)
            run.assert_not_called()
        link = self.root / "link.tar.gz"
        link.symlink_to(self.archive)
        with self.assertRaises(ValueError):
            release.verify_archive(link, self.sha)

    def test_production_requires_both_explicit_confirmations(self):
        with patch.object(release.subprocess, "run") as run:
            for apply, confirmed in ((True, False), (False, True)):
                with self.assertRaises(ValueError):
                    release.deploy(self.archive, self.sha, apply, confirmed)
            run.assert_not_called()

    def test_sdk_commands_use_fixed_project_iap_and_no_local_shell(self):
        with patch.object(release.shutil, "which", return_value="/sdk/gcloud"), \
                patch.object(release.subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()):
            release.deploy(self.archive, self.sha)
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            command = call.args[0]
            self.assertIn("--project=jamallin", command)
            self.assertIn("--zone=us-east1-b", command)
            self.assertIn("--tunnel-through-iap", command)
            self.assertTrue(call.kwargs["check"])
            self.assertNotIn("shell", call.kwargs)
        scp, ssh = [call.args[0] for call in run.call_args_list]
        self.assertEqual(scp[:3], ["gcloud", "compute", "scp"])
        self.assertEqual(ssh[:4], ["gcloud", "compute", "ssh", "foodie"])
        self.assertIn("\"apply\": false", ssh[ssh.index("--command") + 1])

    def remote(self, apply=False, expected=None):
        upload = self.root / "foodie-upload-test.tar.gz"
        upload.write_bytes(self.archive.read_bytes())
        params = {"upload": upload.name, "sha256": expected or self.sha,
                  "release_id": RID, "apply": apply, "unit": UNIT}
        script = release.REMOTE.replace("PARAMETERS", repr(json.dumps(params)))
        with patch.object(Path, "home", return_value=self.root), \
                patch.object(subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()):
            exec(compile(script, "<remote-handoff>", "exec"), {})
        return run, upload

    def test_remote_preflight_preserves_mtime_and_private_permissions(self):
        run, upload = self.remote()
        self.assertFalse(upload.exists())
        self.assertEqual(run.call_count, 1)
        command = run.call_args.args[0]
        self.assertEqual(command[:2], ["sudo", "/usr/bin/python3"])
        self.assertEqual(command[-1], "--check")
        directory = next((self.root / ".foodie-releases").iterdir())
        self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
        self.assertEqual((directory / "manifest.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual(int((directory / "manifest.json").stat().st_mtime), 1700000000)

    def test_remote_apply_preflights_and_waits_for_persistent_service(self):
        run, _ = self.remote(apply=True)
        calls = [call.args[0] for call in run.call_args_list]
        self.assertEqual(calls[0][-1], "--check")
        self.assertEqual(calls[1][:2], ["sudo", "systemd-run"])
        self.assertIn("--wait", calls[1])
        self.assertIn("--unit=" + UNIT, calls[1])
        self.assertIn("--property=TimeoutStopSec=600", calls[1])
        self.assertEqual(calls[1][-2:], ["--apply", "--confirm-off-vm-backup"])
        self.assertEqual(calls[2][:2], ["sudo", "journalctl"])

    def test_failed_service_reports_journal_and_preserves_failure(self):
        upload = self.root / "upload.tar.gz"
        upload.write_bytes(self.archive.read_bytes())
        params = {"upload": upload.name, "sha256": self.sha, "release_id": RID,
                  "apply": True, "unit": UNIT}
        script = release.REMOTE.replace("PARAMETERS", repr(json.dumps(params)))
        failure = subprocess.CalledProcessError(9, "systemd-run")
        with patch.object(Path, "home", return_value=self.root), \
                patch.object(subprocess, "run", side_effect=[None, failure, None]) as run, \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(subprocess.CalledProcessError) as error:
                exec(compile(script, "<remote-handoff>", "exec"), {})
        self.assertEqual(error.exception.returncode, 9)
        self.assertEqual(run.call_args.args[0][:2], ["sudo", "journalctl"])

    def test_ci_safe_output_suppresses_historical_audits_and_preserves_status(self):
        private = "Cold baseline: private production counts and fingerprints"
        for failed in (False, True):
            with self.subTest(failed=failed):
                upload = self.root / "upload.tar.gz"
                upload.write_bytes(self.archive.read_bytes())
                params = {"upload": upload.name, "sha256": self.sha, "release_id": RID,
                          "apply": True, "unit": UNIT, "ci_safe_output": True}
                script = release.REMOTE.replace("PARAMETERS", repr(json.dumps(params)))
                calls = []

                def fake_run(command, **kwargs):
                    calls.append(command)
                    self.assertEqual(kwargs.get("stdout"), subprocess.DEVNULL)
                    self.assertEqual(kwargs.get("stderr"), subprocess.DEVNULL)
                    self.assertNotIn("journalctl", command)
                    # Model a historical rollout printing a private audit to both
                    # streams: inherited descriptors would expose it to Actions.
                    if kwargs.get("stdout") != subprocess.DEVNULL:
                        print(private)
                    if kwargs.get("stderr") != subprocess.DEVNULL:
                        print(private, file=sys.stderr)
                    if failed and "systemd-run" in command:
                        raise subprocess.CalledProcessError(9, command)

                output, errors = io.StringIO(), io.StringIO()
                with patch.object(Path, "home", return_value=self.root), \
                        patch.object(subprocess, "run", side_effect=fake_run), \
                        contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    if failed:
                        with self.assertRaises(subprocess.CalledProcessError) as error:
                            exec(compile(script, "<remote-ci-handoff>", "exec"), {})
                        self.assertEqual(error.exception.returncode, 9)
                    else:
                        exec(compile(script, "<remote-ci-handoff>", "exec"), {})
                self.assertEqual(len(calls), 2)
                self.assertIn(UNIT, output.getvalue())
                self.assertNotIn(private, output.getvalue() + errors.getvalue())

    def test_ci_safe_output_is_forwarded_by_cli(self):
        with patch.object(release, "deploy") as deploy:
            self.assertEqual(release.main([
                "deploy", "--archive", str(self.archive), "--sha256", self.sha,
                "--apply", "--confirm-off-vm-backup", "--ci-safe-output",
            ]), 0)
        deploy.assert_called_once_with(self.archive, self.sha, True, True, True)

    def test_remote_rejects_wrong_digest_before_extraction(self):
        with self.assertRaisesRegex(SystemExit, "checksum"):
            self.remote(expected="0" * 64)
        self.assertFalse((self.root / ".foodie-releases").exists())

    def test_remote_rejects_unsafe_members_and_cleans_only_owned_directory(self):
        for name, kind in (("../escape", tarfile.REGTYPE), ("link", tarfile.SYMTYPE),
                           ("hardlink", tarfile.LNKTYPE), ("manifest.json", tarfile.REGTYPE)):
            with self.subTest(name=name):
                member = tarfile.TarInfo(name)
                member.type = kind
                member.linkname = "/etc/passwd"
                self.make_archive(member)
                with self.assertRaises(ValueError):
                    self.remote()
                self.assertEqual(list((self.root / ".foodie-releases").iterdir()), [])

    def test_status_validates_unit_and_only_reads_journal(self):
        with patch.object(release.subprocess, "run") as run, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(release.main(["status", "--unit", "arbitrary.service"]), 1)
            run.assert_not_called()
            self.assertEqual(release.main(["status", "--unit", UNIT]), 0)
            self.assertIn("sudo journalctl", run.call_args.args[0][5])


if __name__ == "__main__":
    unittest.main()
