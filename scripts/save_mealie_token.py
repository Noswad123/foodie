#!/usr/bin/env python3
"""Prompt locally for a Mealie API token, validate it, and save it privately.

The token is never echoed, passed as a command argument, or printed in output.
No browser credentials or application database files are inspected.
"""

import getpass
import json
import os
import sys
import urllib.error
import urllib.request
import warnings

from foodie_paths import STATE_ROOT, private_directory


TOKEN_PATH = STATE_ROOT / "secrets" / "mealie-token"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None


def validate_and_save(token, destination=TOKEN_PATH):
    if not token or any(char.isspace() for char in token):
        raise ValueError("Provide the token only, without a Bearer prefix or whitespace.")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("A saved token already exists; it has not been overwritten.")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(
        "http://127.0.0.1:9925/api/users/self",
        headers={"Authorization": "Bearer " + token},
    )
    with opener.open(request, timeout=20) as response:
        profile = json.load(response)
    if not profile.get("id"):
        raise ValueError("Mealie did not return an authenticated user profile.")
    if destination.parent.is_symlink():
        raise ValueError("Refusing a symlinked secrets directory.")
    private_directory(destination.parent)
    if destination.parent.stat().st_mode & 0o077:
        raise ValueError("Secrets directory must not be accessible by other users (use chmod 700).")
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(token + "\n")
    except BaseException:
        destination.unlink()
        raise
    return bool(profile.get("admin"))


def main():
    if not sys.stdin.isatty():
        print("Run this command in an interactive terminal so token input stays hidden.", file=sys.stderr)
        return 1
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass("Paste your Mealie API token (hidden): ").strip()
        admin = validate_and_save(token)
    except urllib.error.HTTPError as error:
        print(f"Mealie rejected validation (HTTP {error.code}); no token was saved.", file=sys.stderr)
        return 1
    except (OSError, ValueError, EOFError, urllib.error.URLError, getpass.GetPassWarning) as error:
        print(f"Token was not saved: {error}", file=sys.stderr)
        return 1
    print(f"Token validated and saved privately to {TOKEN_PATH}.")
    if not admin:
        print("This account is not an administrator; create a pre-import backup in Mealie manually.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
