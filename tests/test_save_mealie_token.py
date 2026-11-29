"""Token helper tests; never connect to a real Mealie instance."""

import contextlib
import io
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
import warnings
from unittest.mock import Mock, patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import save_mealie_token as helper


class TokenTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"])
        self.addCleanup(self.temp.cleanup)
        self.destination = Path(self.temp.name) / "state" / "secrets" / "mealie-token"
        self.opener = Mock()
        self.opener.open.side_effect = lambda *a, **kw: io.BytesIO(b'{"id":"user-id","admin":true}')
        self.patcher = patch.object(helper.urllib.request, "build_opener", return_value=self.opener)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_validated_private_save_without_output(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertTrue(helper.validate_and_save("fake-token", self.destination))
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(self.destination.read_text(), "fake-token\n")
        self.assertEqual(stat.S_IMODE(self.destination.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.destination.parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.destination.parent.parent.stat().st_mode), 0o700)
        request = self.opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:9925/api/users/self")
        self.assertEqual(request.headers["Authorization"], "Bearer fake-token")

    def test_fresh_ancestors_are_private_even_with_permissive_umask(self):
        previous = os.umask(0)
        try:
            helper.validate_and_save("fake-token", self.destination)
            restored = os.umask(0)
            self.assertEqual(restored, 0)
        finally:
            os.umask(previous)
        self.assertEqual(stat.S_IMODE(self.destination.parent.parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.destination.parent.stat().st_mode), 0o700)

    def test_rejects_empty_or_malformed_tokens_without_network(self):
        for token in ("", "Bearer fake-token", "token\nother"):
            with self.subTest(token=token), self.assertRaises(ValueError):
                helper.validate_and_save(token, self.destination)
        self.opener.open.assert_not_called()
        self.assertFalse(self.destination.exists())

    def test_existing_file_not_overwritten(self):
        helper.validate_and_save("original-token", self.destination)
        with self.assertRaises(FileExistsError):
            helper.validate_and_save("replacement-token", self.destination)
        self.assertEqual(self.destination.read_text(), "original-token\n")
        self.assertEqual(self.opener.open.call_count, 1)

    def test_failed_validation_saves_nothing(self):
        error = helper.urllib.error.HTTPError(
            "http://127.0.0.1:9925/api/users/self", 401, "Unauthorized", {}, io.BytesIO(b""))
        self.addCleanup(error.close)
        self.opener.open.side_effect = error
        with self.assertRaises(helper.urllib.error.HTTPError):
            helper.validate_and_save("fake-token", self.destination)
        self.assertFalse(self.destination.parent.exists())

    def test_rejects_redirects(self):
        self.assertIsNone(helper.NoRedirect().redirect_request(None, None, 302, "", {}, "http://elsewhere"))

    def test_noninteractive_input_rejected_without_prompting(self):
        with patch.object(helper.sys.stdin, "isatty", return_value=False), \
                patch.object(helper.getpass, "getpass") as prompt, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(helper.main(), 1)
        prompt.assert_not_called()

    def test_interactive_input_uses_hidden_prompt_without_printing_token(self):
        output = io.StringIO()
        with patch.object(helper.sys.stdin, "isatty", return_value=True), \
                patch.object(helper.getpass, "getpass", return_value="fake-token") as prompt, \
                patch.object(helper, "validate_and_save", return_value=True) as save, \
                contextlib.redirect_stdout(output):
            self.assertEqual(helper.main(), 0)
        prompt.assert_called_once_with("Paste your Mealie API token (hidden): ")
        save.assert_called_once_with("fake-token")
        self.assertNotIn("fake-token", output.getvalue())
        self.opener.open.assert_not_called()

    def test_getpass_echo_warning_aborts_without_saving(self):
        def unsafe_prompt(*args, **kwargs):
            warnings.warn("Cannot hide input", helper.getpass.GetPassWarning)

        with patch.object(helper.sys.stdin, "isatty", return_value=True), \
                patch.object(helper.getpass, "getpass", side_effect=unsafe_prompt), \
                patch.object(helper, "validate_and_save") as save, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(helper.main(), 1)
        save.assert_not_called()
        self.opener.open.assert_not_called()

    def test_rejects_symlinked_directory(self):
        self.destination.parent.parent.mkdir()
        self.destination.parent.symlink_to(Path(self.temp.name), target_is_directory=True)
        with self.assertRaises(ValueError):
            helper.validate_and_save("fake-token", self.destination)
        self.assertFalse((Path(self.temp.name) / "mealie-token").exists())


if __name__ == "__main__":
    unittest.main()
