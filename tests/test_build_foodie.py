"""Source/build helper checks never compile, download, push, or deploy."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_foodie as builder
from test_identity_source_history import SourceFixture


class SourceBuildTests(SourceFixture):
    def test_clean_parent_without_upstream_ancestry_or_nested_git(self):
        details = builder.inspect_source(self.root)
        self.assertEqual(details["source_commit"], self.git("rev-parse", "HEAD").strip())
        self.assertNotEqual(details["source_commit"], details["baseline_commit"])
        self.assertEqual(details["source_path"], str(self.root))
        self.assertEqual(details["dockerfile"], str(self.root / "server/docker/Dockerfile"))
        self.assertFalse(details["push"])
        self.assertFalse(details["deploy"])

    def test_dirty_parent_rejected_even_outside_application(self):
        for path in ("client/app/page.vue", "server/src/backend.py", "unreviewed.txt"):
            with self.subTest(path=path):
                self.write(path, "dirty")
                with self.assertRaisesRegex(ValueError, "dirty"):
                    builder.inspect_source(self.root)

    def test_clean_backend_tamper_still_rejected(self):
        self.write("server/src/backend.py", "tampered")
        self.commit()
        with self.assertRaisesRegex(ValueError, "Backend integrity"):
            builder.inspect_source(self.root)

    def test_gitlink_rejected(self):
        original = builder.git
        def git(directory, *args):
            if args[:2] == ("ls-files", "--stage"):
                return "160000 " + "a" * 40 + " 0\tclient"
            return original(directory, *args)
        with patch.object(builder, "git", side_effect=git), self.assertRaisesRegex(ValueError, "gitlinks"):
            builder.inspect_source(self.root)

    def test_source_build_command_uses_root_context(self):
        details = builder.inspect_source(self.root, tag="foodie:test")
        command = builder.build_command(details)
        self.assertEqual(command[:2], ["docker", "build"])
        self.assertEqual(command[-1], str(self.root))
        self.assertIn(str(self.root / "server/docker/Dockerfile"), command)
        self.assertIn("COMMIT=" + details["source_commit"], command)
        self.assertNotIn("push", command)

    def test_default_mode_cannot_build(self):
        details = builder.inspect_source(self.root)
        with (patch.object(builder, "inspect_source", return_value=details),
              patch.object(builder, "ensure_builder_capacity") as capacity, patch("builtins.print")):
            self.assertEqual(builder.main([]), 0)
        capacity.assert_not_called()

    def test_low_memory_vm_rejected_before_build(self):
        response = subprocess.CompletedProcess([], 0, str(1024 ** 3))
        with patch.object(builder.subprocess, "run", return_value=response), self.assertRaises(ValueError):
            builder.ensure_builder_capacity()

    def test_bad_image_tag_rejected(self):
        for tag in ("-bad", "contains whitespace"):
            with self.subTest(tag=tag), self.assertRaisesRegex(ValueError, "Invalid image tag"):
                builder.inspect_source(self.root, tag=tag)


if __name__ == "__main__":
    unittest.main()
