#!/usr/bin/env python3
"""Build one portable, offline HTML file from Foodie's reviewed image assets."""

import argparse
import base64
import os
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET


BRANDING = Path(__file__).resolve().parents[1] / "branding"
ASSETS = {
    "ICON": ("foodie-icon.svg", "image/svg+xml"),
    "ICON_MONO": ("foodie-icon-mono.svg", "image/svg+xml"),
    "LOGO_LIGHT": ("foodie-logo.svg", "image/svg+xml"),
    "LOGO_DARK": ("foodie-logo-dark.svg", "image/svg+xml"),
    "LOGO_PNG": ("foodie-logo.png", "image/png"),
    "ICON_PNG": ("foodie-icon.png", "image/png"),
    "BOARD_PNG": ("preview.png", "image/png"),
}


def render(branding=BRANDING):
    document = (branding / "gallery.template.html").read_text(encoding="utf-8")
    for key, (name, mime) in ASSETS.items():
        source = branding / name
        if source.is_symlink():
            raise ValueError("Gallery assets must be regular files, not symlinks")
        content = source.read_bytes()
        if mime == "image/svg+xml":
            if b"<!DOCTYPE" in content or b"<!ENTITY" in content:
                raise ValueError("SVG declarations are not allowed")
            svg = ET.fromstring(content)
            for element in svg.iter():
                if element.tag.rsplit("}", 1)[-1] in ("script", "foreignObject", "image"):
                    raise ValueError("Gallery SVG must contain only self-contained artwork")
                if any("href" in name or name.lower().startswith("on") for name in element.attrib):
                    raise ValueError("SVG references/event handlers are not allowed")
        elif not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Gallery raster asset must be PNG")
        uri = "data:" + mime + ";base64," + base64.b64encode(content).decode("ascii")
        document = document.replace("@@" + key + "@@", uri)
    if re.search(r"@@[A-Z_]+@@", document):
        raise ValueError("Unresolved gallery asset placeholder")
    return document


def write_gallery(output, branding=BRANDING):
    content = render(branding).encode("utf-8")
    fd, temporary = tempfile.mkstemp(prefix=".foodie-gallery-", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o644)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return len(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=BRANDING / "index.html")
    args = parser.parse_args()
    size = write_gallery(args.output)
    print(f"Created self-contained image gallery: {args.output} ({size:,} bytes)")


if __name__ == "__main__":
    main()
