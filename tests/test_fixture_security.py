"""Offline fixture preservation and redacted scanner regression tests."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_secrets as scanner
import source_contract as contract

RECIPES = {
    "detroit-style-pepperoni-pizza": (8, 5, 12,
        "71e3a7ed28392a3a9735f008b393239b7b16c0ef335f48cedca756d25394e476"),
    "nutty-umami-noodles-with-scallion-brown-butter-and-snow-peas-recipe": (10, 6, 12,
        "1bfa13593369221a4df3db65f0f596b72971977100c581aa482dbb128875adbc"),
}


class FixtureSecurityTests(unittest.TestCase):
    def test_complete_recipe_metadata_matches_approved_upstream_fingerprints(self):
        for slug, (ingredients, steps, tags, digest) in RECIPES.items():
            with self.subTest(fixture=slug):
                data = (ROOT / "server/tests/data/html" / (slug + ".html")).read_bytes()
                self.assertEqual(scanner.findings(data), [])
                nodes = scanner.recipe_nodes(data)
                canonical = json.dumps(nodes, sort_keys=True, ensure_ascii=True,
                                       separators=(",", ":")).encode()
                self.assertEqual(hashlib.sha256(canonical).hexdigest(), digest)
                self.assertEqual(len(nodes), 1)
                recipe = nodes[0]
                self.assertEqual(len(recipe["recipeIngredient"]), ingredients)
                self.assertEqual(len(recipe["recipeInstructions"]), steps)
                self.assertEqual(len(recipe["keywords"]), tags)
                self.assertTrue(recipe["image"] and recipe["recipeYield"])
                self.assertEqual(data.count(b"<script"), 1)
                if slug.startswith("detroit"):
                    self.assertEqual(recipe["url"], "https://www.bonappetit.com/recipe/detroit-style-pepperoni-pizza")
                    self.assertEqual({tag.title() for tag in recipe["keywords"]}, {
                        "Pizza", "Basil", "Dough", "Dinner", "Oregano", "Mozzarella", "Olive Oil",
                        "Pizza Dough", "Basically", "Flour", "Web", "Web Recipe"})

    def test_all_47_fixtures_including_18_archives_match_merged_inventory(self):
        expected = contract.fixture_inventory(ROOT)
        self.assertEqual(len(expected), 47)
        self.assertEqual(sum(name.endswith(".zip") for name in expected), 18)
        files = {name: (ROOT / name).read_bytes() for name in expected}
        for name in ("test-fixtures.json", "sanitized-fixtures.json"):
            path = "upstream/mealie/" + name
            files[path] = (ROOT / path).read_bytes()
        self.assertEqual(contract.fixture_inventory(ROOT, files), expected)
        override = json.loads(files["upstream/mealie/sanitized-fixtures.json"])
        for name, entry in override["files"].items():
            changed = {**files, "server/" + name: b"tampered"}
            with self.assertRaisesRegex(ValueError, "fixture integrity"):
                contract.fixture_inventory(ROOT, changed)
            self.assertNotEqual(entry["upstream_blob"], entry["sanitized_blob"])


class ScannerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="foodie-security-", dir=os.environ["TMPDIR"])
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        scanner.git(self.root, "init", "--quiet")

    def test_patterns_detect_bytes_and_named_secrets_without_literal_credentials(self):
        for prefix in (b"AK" + b"IA", b"AS" + b"IA"):
            self.assertEqual(scanner.findings(prefix + b"A" * 16), [("aws-access-key", 1)])
        for field in (b"aws_secret_access_key", b"secretAccessKey", b"AWS_SECRET_KEY"):
            self.assertEqual(scanner.findings(field + b'": "' + b"aB9/" * 10 + b'"'),
                             [("aws-secret-field", 1)])
        self.assertEqual(scanner.findings(b"gh" + b"p_" + b"a" * 36), [("github-token", 1)])
        self.assertEqual(scanner.findings(b"\0\n" + b"AK" + b"IA" + b"A" * 16),
                         [("aws-access-key", 2)])

    def test_worktree_includes_new_nonignored_files_and_output_is_redacted(self):
        secret = b"AK" + b"IA" + b"A" * 16
        (self.root / ".gitignore").write_text("ignored\n")
        (self.root / "ignored").write_bytes(secret)
        (self.root / "new.txt").write_bytes(b"safe\n" + secret)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertTrue(scanner.scan(self.root))
        self.assertTrue(secret.decode() not in output.getvalue())
        self.assertIn('path="new.txt" line=2 count=1', output.getvalue())
        self.assertIn("files=2 findings=1", output.getvalue())

    def test_revision_reads_only_local_tree_not_worktree_and_never_lazy_fetches(self):
        secret = b"AS" + b"IA" + b"A" * 16
        env = {**os.environ, "GIT_NO_LAZY_FETCH": "1"}
        oid = subprocess.check_output(["git", "-C", str(self.root), "hash-object", "-w", "--stdin"],
                                      input=secret, env=env).decode().strip()
        tree = subprocess.check_output(["git", "-C", str(self.root), "mktree"],
                                       input=f"100644 blob {oid}\ttracked.txt\n".encode(), env=env).decode().strip()
        (self.root / "tracked.txt").write_text("safe working tree")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertTrue(scanner.scan(self.root, tree))
        self.assertTrue(secret.decode() not in output.getvalue())
        self.assertIn("files=1 findings=1", output.getvalue())
        with patch.object(scanner.subprocess, "check_output", return_value=b"") as run:
            scanner.git(self.root, "ls-tree", "HEAD")
        self.assertEqual(run.call_args.kwargs["env"]["GIT_NO_LAZY_FETCH"], "1")

    def test_oversize_and_missing_tracked_file_fail_closed(self):
        (self.root / "large").write_bytes(b"x" * 12)
        output = io.StringIO()
        with patch.object(scanner, "MAX_BYTES", 10), contextlib.redirect_stdout(output):
            self.assertTrue(scanner.scan(self.root))
        self.assertIn('unscannable path="large" count=1', output.getvalue())
        with patch.object(scanner, "git", side_effect=[b"missing\0", b""]), contextlib.redirect_stdout(output):
            self.assertTrue(scanner.scan(self.root))
        self.assertIn('unscannable path="missing" count=1', output.getvalue())

    def test_intended_worktree_deletions_are_skipped_but_revision_is_still_scanned(self):
        secret = b"AK" + b"IA" + b"A" * 16
        path = self.root / "removed.txt"
        path.write_bytes(secret)
        scanner.git(self.root, "add", "removed.txt")
        tree = scanner.git(self.root, "write-tree").decode().strip()
        path.unlink()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertFalse(scanner.scan(self.root))
        self.assertIn("deleted_paths=1", output.getvalue())
        self.assertIn("files=0 findings=0", output.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(scanner.scan(self.root, tree))

    def test_deleted_listing_cannot_hide_reappeared_or_unreadable_inputs(self):
        path = self.root / "returned.txt"
        path.write_bytes(b"AK" + b"IA" + b"A" * 16)
        with patch.object(scanner, "git", side_effect=[b"returned.txt\0", b"returned.txt\0"]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(scanner.scan(self.root))
        with patch.object(scanner, "git", side_effect=[b"returned.txt\0", b"returned.txt\0"]), \
                patch.object(Path, "open", side_effect=PermissionError), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(scanner.scan(self.root))

    def test_extractor_refuses_credentials_inside_recipe_but_discards_page_config(self):
        secret = "AK" + "IA" + "A" * 16
        recipe = {"@type": "Recipe", "name": "safe"}
        html = '<script type="application/ld+json">' + json.dumps(recipe) + '</script>'
        self.assertEqual(scanner.recipe_nodes((html + secret).encode()), [recipe])
        with self.assertRaises(ValueError):
            scanner.recipe_nodes(html.replace("safe", secret).encode())
        for malformed in (b"<html></html>", b'<script type="application/ld+json">broken</script>'):
            with self.assertRaises(ValueError):
                scanner.recipe_nodes(malformed)


if __name__ == "__main__":
    unittest.main()
