"""Small localhost-only Mealie client; never prints or persists bearer tokens."""

import json
from pathlib import Path
import stat
import urllib.error
import urllib.parse
import urllib.request

from foodie_paths import STATE_ROOT


ROOT = STATE_ROOT
BASE_URL = "http://127.0.0.1:9925"


class APIError(RuntimeError):
    def __init__(self, method, path, status):
        self.status = status
        super().__init__(f"Mealie {method} {path.split('?')[0]} returned HTTP {status}")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None


class MealieClient:
    def __init__(self, token_path=None):
        token_path = Path(token_path) if token_path else ROOT / "secrets" / "mealie-token"
        mode = token_path.lstat().st_mode
        if not stat.S_ISREG(mode) or mode & 0o077:
            raise ValueError("Token must be a private regular file, not a symlink")
        self._token = token_path.read_text(encoding="utf-8").strip()
        if not self._token or any(char.isspace() for char in self._token):
            raise ValueError("Invalid token file")
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def request(self, method, path, data=None, *, raw=None, content_type=None, timeout=90, binary=False):
        parsed = urllib.parse.urlsplit(path)
        if (parsed.scheme or parsed.netloc or not parsed.path.startswith("/api/")
                or not path.startswith("/api/") or "\\" in path
                or any(ord(char) <= 32 or ord(char) == 127 for char in path)):
            raise ValueError("Only local Mealie API paths are allowed")
        headers = {"Authorization": "Bearer " + self._token}
        if data is not None:
            if raw is not None:
                raise ValueError("Cannot send both JSON and raw data")
            raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
            content_type = "application/json"
        if content_type:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(BASE_URL + path, data=raw, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=timeout) as response:
                body = response.read()
                if binary:
                    return body
                return json.loads(body) if body else None
        except urllib.error.HTTPError as error:
            status = error.code
            error.close()
            raise APIError(method, path, status) from None
        except urllib.error.URLError:
            raise RuntimeError(f"Cannot reach local Mealie during {method} {path.split('?')[0]}") from None

    def all_recipes(self):
        recipes = []
        page = 1
        while True:
            data = self.request("GET", f"/api/recipes?page={page}&perPage=100")
            recipes.extend(data["items"])
            if page >= data["total_pages"] or not data["items"]:
                if len(recipes) != data["total"]:
                    raise RuntimeError("Recipe list changed during pagination; retry after edits stop")
                return recipes
            page += 1


if __name__ == "__main__":
    client = MealieClient()
    profile = client.request("GET", "/api/users/self")
    prefs = client.request("GET", "/api/households/preferences")
    print(json.dumps({
        "authenticated": True,
        "admin": profile.get("admin"),
        "groupId": profile.get("groupId"),
        "householdId": profile.get("householdId"),
        "householdRecipePublic": prefs.get("recipePublic"),
        "existingRecipes": len(client.all_recipes()),
    }, indent=2))
