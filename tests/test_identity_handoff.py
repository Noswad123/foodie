"""Opt-in handoff round-trip: private extraction, copy-only build, runtime tests."""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
import uuid


ROOT = Path(__file__).resolve().parents[1]
HANDOFF = os.environ.get("FOODIE_IDENTITY_HANDOFF")


@unittest.skipUnless(HANDOFF, "Opt-in packaged-image round-trip")
class HandoffTests(unittest.TestCase):
    def test_private_extraction_build_and_runtime(self):
        with tempfile.TemporaryDirectory(prefix="identity-handoff-", dir=os.environ["TMPDIR"]) as directory:
            context = Path(directory) / "release"
            context.mkdir(mode=0o700)
            with tarfile.open(HANDOFF, "r:gz") as archive:
                archive.extractall(context, filter="data")
            # Reproduce a restrictive operator umask/SCP before the apply-time
            # normalization. The resulting image must still serve all its files.
            for path in context.rglob("*"):
                path.chmod(0o700 if path.is_dir() else 0o600)
            spec = importlib.util.spec_from_file_location("rollout_handoff", context / "rollout.py")
            rollout = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(rollout)
            manifest, _ = rollout.validate_release(context)
            rollout.prepare_build_context(context)
            alias = "foodie:handoff-test-" + uuid.uuid4().hex
            command = ["docker", "build", "--network=none", "--pull=false", "--platform", "linux/amd64",
                       "--tag", alias, "--build-arg", "RELEASE_ID=" + manifest["release_id"],
                       "--build-arg", "SOURCE_SHA256=" + manifest["snapshot_sha256"],
                       "--build-arg", "BASE_COMMIT=" + manifest["base_commit"], str(context)]
            built = False
            try:
                subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
                built = True
                environment = dict(os.environ, FOODIE_IDENTITY_TEST_IMAGE=alias,
                                   FOODIE_IDENTITY_TEST_RELEASE=str(context), PYTHONDONTWRITEBYTECODE="1")
                subprocess.run([sys.executable, "-W", "error::ResourceWarning", "-m", "unittest", "discover",
                                "-s", "tests", "-p", "test_identity_image.py", "-q"],
                               cwd=ROOT, env=environment, check=True)
            finally:
                if built:
                    subprocess.run(["docker", "image", "rm", alias], check=True,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


if __name__ == "__main__":
    unittest.main()
