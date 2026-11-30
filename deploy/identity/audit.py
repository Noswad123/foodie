#!/usr/bin/env python3
"""Private, read-only container audit. Feed this file to Mealie's Python stdin."""
import contextlib
import hashlib
import json
import os
import re
import sys
import sysconfig
import urllib.request


def fingerprint_rows(rows, *, max_rows=100000, max_bytes=32 * 1024**2):
    """Hash a bounded multiset of already-selected safe columns, without a PK."""
    serialized, size = [], 0
    for row in rows:
        line = json.dumps(dict(row), default=str, sort_keys=True) + "\n"
        size += len(line.encode())
        if len(serialized) >= max_rows or size > max_bytes:
            raise ValueError("Recipe fingerprint limit exceeded")
        serialized.append(line)
    fingerprint = hashlib.sha256()
    for line in sorted(serialized):
        fingerprint.update(line.encode())
    return fingerprint.hexdigest()


def hex_color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("Invalid theme color")
    return value.upper()


def database_audit():
    # Imports may load the installed private settings, but must never log them.
    import sqlalchemy as sa
    from mealie.core.config import get_app_settings
    from mealie.db.db_setup import session_context
    from mealie.db.models import _all_models as models
    from mealie.db.models.household.preferences import HouseholdPreferencesModel

    settings = get_app_settings()
    if settings.DB_ENGINE != "sqlite" or settings.ALLOW_SIGNUP:
        raise ValueError("Unsafe database or signup settings")
    recipe = models.RecipeModel.__table__
    ingredient = models.RecipeIngredientModel.__table__
    privacy = models.RecipeSettings.__table__
    household = HouseholdPreferencesModel.__table__
    user = models.User.__table__
    with session_context() as session:
        session.execute(sa.text("PRAGMA query_only=ON"))
        if session.execute(sa.text("PRAGMA query_only")).scalar() != 1:
            raise ValueError("Read-only guard unavailable")
        def count(table, condition=None):
            query = sa.select(sa.func.count()).select_from(table)
            return session.execute(query.where(condition) if condition is not None else query).scalar_one()

        tables = {recipe.name: recipe}
        for table in recipe.metadata.tables.values():
            if "recipe_id" in table.c:
                tables[table.name] = table
        # Include child rows (steps, substitutions, etc.) transitively, and the
        # food/unit dictionaries reached through ingredient foreign keys.
        for name in ("food_id", "unit_id"):
            for fk in ingredient.c[name].foreign_keys:
                tables[fk.column.table.name] = fk.column.table
        while True:
            children = {t.name: t for t in recipe.metadata.tables.values()
                        if any(fk.column.table.name in tables for fk in t.foreign_keys)
                        and t.name not in {user.name, household.name}}
            previous = len(tables)
            tables.update(children)
            if len(tables) == previous:
                break
        fingerprint = hashlib.sha256()
        for name, table in sorted(tables.items()):
            # No credential-bearing columns are ever selected or hashed.
            columns = [c for c in table.c if not any(
                word in c.name.lower() for word in ("password", "token", "secret", "session", "email"))]
            fingerprint.update((name + "\n").encode())
            rows = (row._mapping for row in session.execute(sa.select(*columns)))
            fingerprint.update((fingerprint_rows(rows) + "\n").encode())
        defaults = [dict(row._mapping) for row in session.execute(sa.select(
            household.c.id, household.c.private_household,
            *[c for c in household.c if c.name.startswith("recipe_")]
        ).order_by(household.c.id))]
        return {"recipes": count(recipe), "ingredients": count(ingredient),
                "subrecipe_refs": count(ingredient, ingredient.c.referenced_recipe_id.is_not(None)),
                "private_recipes": count(privacy, privacy.c.public.is_(False)),
                "public_recipes": count(privacy, privacy.c.public.is_(True)),
                "unknown_privacy": count(privacy, privacy.c.public.is_(None)),
                "recipe_settings": count(privacy), "admins": count(user, user.c.admin.is_(True)),
                "households": len(defaults),
                "household_defaults_sha256": hashlib.sha256(json.dumps(defaults, default=str, sort_keys=True).encode()).hexdigest(),
                "private_households": count(household, household.c.private_household.is_(True)),
                "private_recipe_defaults": count(household, household.c.recipe_public.is_(False)),
                "allow_signup": False, "recipe_sha256": fingerprint.hexdigest()}


def http_audit(expected=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def fetch(path, limit=1024 * 1024):
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Nonlocal audit URL")
        with opener.open("http://127.0.0.1:9000" + path, timeout=30) as response:
            data = response.read(limit + 1)
            if response.status != 200 or len(data) > limit:
                raise ValueError("Invalid HTTP response")
            return data

    about = json.loads(fetch("/api/app/about"))
    if about.get("version", "").lstrip("v") != "3.31.0" or about.get("allowSignup") is not False:
        raise ValueError("Unexpected API version or signup state")
    if expected is not None:
        if about.get("brandingName") != "Foodie" or about.get("production") is not True:
            raise ValueError("Unexpected branding or production state")
        theme = json.loads(fetch("/api/app/about/theme"))
        for key, value in expected["theme"].items():
            if hex_color(theme.get(key)) != hex_color(value):
                raise ValueError("Unexpected theme")
        manifest = json.loads(fetch("/manifest.webmanifest"))
        if (manifest.get("name") != "Foodie" or manifest.get("short_name") != "Foodie"
                or manifest.get("background_color") != "#FFF8EA"
                or not manifest.get("description", "").startswith("Foodie")):
            raise ValueError("Unexpected manifest")
        if hex_color(manifest.get("theme_color")) != hex_color(expected["theme"]["lightPrimary"]):
            raise ValueError("Unexpected manifest theme color")
        if hashlib.sha256(fetch("/api/app/about/branding-logo")).hexdigest() != expected["logo"]:
            raise ValueError("Unexpected branding SVG")
        if hashlib.sha256(fetch("/foodie-source.tar.gz", 30 * 1024**2)).hexdigest() != expected["source"]:
            raise ValueError("Unexpected source archive")
        for path, checksum in expected["icons"].items():
            data = fetch(path)
            if not data.startswith(b"\x89PNG\r\n\x1a\n") or hashlib.sha256(data).hexdigest() != checksum:
                raise ValueError("Unexpected PNG icon")
    return {"version": "v3.31.0", "allow_signup": False, "identity_verified": expected is not None}


def main():
    os.environ.update(TESTING="false", SQLITE_MIGRATE_JOURNAL_WAL="false", PRODUCTION="true")
    # The pinned package's console-only config avoids opening /app/data/mealie.log.
    # This changes logging only; database TESTING mode remains disabled.
    os.environ["LOG_CONFIG_OVERRIDE"] = sysconfig.get_path("purelib") + "/mealie/core/logger/logconf.test.json"
    try:
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            result = http_audit(json.loads(sys.argv[2]) if len(sys.argv) > 2 else None) if "--http" in sys.argv else database_audit()
        print(json.dumps(result, sort_keys=True))
    except Exception as error:
        result = {"error": "Read-only audit failed; no private details emitted", "exception_type": type(error).__name__}
        cause = error
        while cause.__cause__ is not None:
            cause = cause.__cause__
        result["cause_type"] = type(cause).__name__
        if type(getattr(cause, "errno", None)) is int:
            result["errno"] = cause.errno
        trace = error.__traceback__
        while trace.tb_next is not None:
            trace = trace.tb_next
        result["exception_site"] = trace.tb_frame.f_globals.get("__name__", "unknown") + ":" + str(trace.tb_lineno)
        sqlite_error = getattr(getattr(error, "orig", error), "sqlite_errorname", None)
        if isinstance(sqlite_error, str) and re.fullmatch(r"SQLITE_[A-Z_]+", sqlite_error):
            result["sqlite_errorname"] = sqlite_error
        print(json.dumps(result, sort_keys=True))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
