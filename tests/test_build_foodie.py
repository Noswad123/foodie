"""Source/build helper checks never compile, download, push, or deploy."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_foodie as builder


class SourceBuildTests(unittest.TestCase):
    def test_real_fork_pin_and_license_without_docker(self):
        details = builder.inspect_source()
        self.assertEqual(details["source_commit"], "c87f20d1293b6e7732afe1b25d07ed79152b75a8")
        self.assertEqual(details["fork_url"], "https://github.com/Noswad123/mealie.git")
        self.assertTrue(Path(details["dockerfile"]).is_file())
        self.assertFalse(details["deploy"])
        self.assertFalse(details["push"])

    def test_source_build_command_uses_real_production_context(self):
        details = builder.inspect_source(tag="foodie:test")
        command = builder.build_command(details)
        self.assertEqual(command[:2], ["docker", "build"])
        self.assertEqual(command[-1], str(ROOT / "app" / "mealie"))
        self.assertIn(str(ROOT / "app" / "mealie" / "docker" / "Dockerfile"), command)
        self.assertIn("COMMIT=" + details["source_commit"], command)
        self.assertNotIn("push", command)

    def test_default_mode_cannot_build(self):
        with patch.object(builder, "ensure_builder_capacity") as capacity, \
                patch("builtins.print"):
            self.assertEqual(builder.main([]), 0)
        capacity.assert_not_called()

    def test_low_memory_vm_rejected_before_build(self):
        response = subprocess.CompletedProcess([], 0, str(1024 ** 3))
        with patch.object(builder.subprocess, "run", return_value=response), self.assertRaises(ValueError):
            builder.ensure_builder_capacity()

    def test_bad_image_tag_rejected(self):
        for tag in ("-bad", "contains whitespace"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                builder.inspect_source(tag=tag)


if __name__ == "__main__":
    unittest.main()
