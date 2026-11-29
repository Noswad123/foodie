"""Offline state-path and localhost client safety tests using synthetic files only."""

import importlib.util
import io
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import backup_mealie
import create_cloud_bundle
import foodie_paths
import mealie_api
import save_mealie_token


class PathTests(unittest.TestCase):
    def load_paths(self, override=None):
        environment = dict(os.environ)
        environment.pop("FOODIE_STATE_DIR", None)
        if override is not None:
            environment["FOODIE_STATE_DIR"] = override
        spec = importlib.util.spec_from_file_location("isolated_foodie_paths", ROOT / "scripts" / "foodie_paths.py")
        module = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, environment, clear=True):
            spec.loader.exec_module(module)
        return module

    def test_default_state_is_literal_home_location_not_checkout(self):
        paths = self.load_paths()
        self.assertEqual(paths.REPO_ROOT, ROOT)
        self.assertEqual(paths.STATE_ROOT, Path.home() / ".local/share/foodie/state")
        self.assertNotEqual(paths.STATE_ROOT, paths.REPO_ROOT)
        self.assertNotIn(paths.REPO_ROOT, paths.STATE_ROOT.parents)

    def test_absolute_and_home_expanded_overrides(self):
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as directory:
            override = Path(directory) / "missing-state"
            self.assertEqual(self.load_paths(str(override)).STATE_ROOT, override)
            self.assertFalse(override.exists())
        self.assertEqual(self.load_paths("~/foodie-test-state").STATE_ROOT, Path.home() / "foodie-test-state")

    def test_relative_and_empty_overrides_rejected(self):
        for override in ("", ".", "state", "../state"):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.load_paths(override)

    def test_checkout_state_overrides_rejected_without_creating_files(self):
        for override in (ROOT, ROOT / "ignored-state"):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.load_paths(str(override))

    def test_external_symlink_cannot_point_state_into_checkout(self):
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as directory:
            alias = Path(directory) / "state-alias"
            alias.symlink_to(ROOT / "ignored-state", target_is_directory=True)
            with self.assertRaises(ValueError):
                self.load_paths(str(alias))

    def test_nested_backup_and_export_symlinks_cannot_enter_checkout(self):
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as directory:
            state = Path(directory) / "state"
            state.mkdir(mode=0o700)
            for name in ("backups", "exports"):
                with self.subTest(name=name):
                    destination = state / name
                    destination.symlink_to(ROOT / "ignored-state" / name, target_is_directory=True)
                    with self.assertRaises(ValueError):
                        foodie_paths.private_directory(destination)
                    with self.assertRaises(ValueError):
                        foodie_paths.private_directory(destination / "nested")


    def test_override_reaches_helpers_without_reading_or_creating_state(self):
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as directory:
            state = Path(directory) / "missing-state"
            paths = self.load_paths(str(state))
            with patch.dict(sys.modules, {"foodie_paths": paths}), \
                    patch.object(Path, "read_text", side_effect=AssertionError("Unexpected state read")), \
                    patch.object(Path, "read_bytes", side_effect=AssertionError("Unexpected state read")):
                for name in ("mealie_api", "backup_mealie", "save_mealie_token", "create_cloud_bundle"):
                    spec = importlib.util.spec_from_file_location("isolated_" + name, ROOT / "scripts" / (name + ".py"))
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    self.assertEqual(module.STATE_ROOT, state)
                    if name == "mealie_api":
                        self.assertEqual(module.ROOT, state)
                    if name == "save_mealie_token":
                        self.assertEqual(module.TOKEN_PATH, state / "secrets" / "mealie-token")
            self.assertFalse(state.exists())

    def test_helpers_share_state_but_bundle_defaults_to_repo_configs(self):
        self.assertEqual(mealie_api.ROOT, foodie_paths.STATE_ROOT)
        self.assertEqual(backup_mealie.STATE_ROOT, foodie_paths.STATE_ROOT)
        self.assertEqual(create_cloud_bundle.STATE_ROOT, foodie_paths.STATE_ROOT)
        self.assertEqual(save_mealie_token.TOKEN_PATH, foodie_paths.STATE_ROOT / "secrets" / "mealie-token")
        self.assertEqual(create_cloud_bundle.package.__defaults__, (ROOT / "deploy" / "gcloud",))


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"])
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.token = self.root / "mealie-token"
        self.token.write_text("synthetic-token\n")
        self.token.chmod(0o600)
        self.opener = Mock()
        self.opener.open.side_effect = lambda *a, **kw: io.BytesIO(b'{"ok":true}')
        patcher = patch.object(mealie_api.urllib.request, "build_opener", return_value=self.opener)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_default_token_path_uses_state(self):
        secrets = self.root / "secrets"
        secrets.mkdir(mode=0o700)
        self.token.rename(secrets / "mealie-token")
        with patch.object(mealie_api, "ROOT", self.root):
            client = mealie_api.MealieClient()
        self.assertEqual(client.request("GET", "/api/users/self"), {"ok": True})
        request = self.opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:9925/api/users/self")

    def test_only_private_regular_token_files(self):
        directory = self.root / "directory"
        directory.mkdir(mode=0o700)
        link = self.root / "link"
        link.symlink_to(self.token)
        fifo = self.root / "fifo"
        os.mkfifo(fifo, mode=0o600)
        self.assertTrue(stat.S_ISFIFO(fifo.stat().st_mode))
        for path in (directory, link, fifo):
            with self.subTest(path=path.name), self.assertRaises(ValueError):
                mealie_api.MealieClient(path)
        self.token.chmod(0o644)
        with self.assertRaises(ValueError):
            mealie_api.MealieClient(self.token)
        self.opener.open.assert_not_called()

    def test_non_api_or_authority_escape_paths_never_reach_network(self):
        client = mealie_api.MealieClient(self.token)
        for path in ("https://elsewhere/api/users/self", "//elsewhere/api/users/self",
                     "/users/self", "/api", "api/users/self", "/api/users\n/self",
                     "/api/users\r/self", "/api/\\elsewhere", " /api/users/self"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                client.request("GET", path)
        self.opener.open.assert_not_called()

    def test_query_stays_on_local_api(self):
        client = mealie_api.MealieClient(self.token)
        client.request("GET", "/api/recipes?page=1&perPage=100")
        request = self.opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:9925/api/recipes?page=1&perPage=100")
        self.assertIsNone(mealie_api.NoRedirect().redirect_request(None, None, 302, "", {}, "https://elsewhere"))


if __name__ == "__main__":
    unittest.main()
