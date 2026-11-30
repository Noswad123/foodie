#!/usr/bin/env python3
"""Render approved artwork without changes to its geometry or fonts."""
import base64
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SIZES = {"icon.png": 512, "icons/icon-x64.png": 64,
         "icons/apple-touch-icon.png": 180, "icons/favicon-16x16.png": 16,
         "icons/favicon-32x32.png": 32, "icons/mstile-150x150.png": 150,
         "icons/android-chrome-192x192.png": 192,
         "icons/android-chrome-512x512.png": 512}


def generate(root=ROOT):
    public = root / "client/public"
    branding = public / "branding"
    branding.mkdir(parents=True, exist_ok=True)
    for name in ("foodie-icon.svg", "foodie-icon-mono.svg", "foodie-logo.svg", "foodie-logo-dark.svg"):
        (branding / name).write_bytes((root / "branding" / name).read_bytes())
    def embedded(name):
        return "data:image/svg+xml;base64," + base64.b64encode((branding / name).read_bytes()).decode()
    mask = '<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512"><rect width="512" height="512" fill="#142C38"/><image x="76.8" y="76.8" width="358.4" height="358.4" href="' + embedded("foodie-icon.svg") + '"/></svg>\n'
    social = '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630"><rect width="1200" height="630" fill="#FFF8EA"/><image x="180" y="195" width="840" height="240" href="' + embedded("foodie-logo.svg") + '"/></svg>\n'
    (branding / "foodie-maskable.svg").write_text(mask)
    (branding / "foodie-social.svg").write_text(social)
    for relative, size in SIZES.items():
        target = public / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", str(target), str(branding / "foodie-icon.svg")], check=True)
    for size in (192, 512):
        subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", str(public / f"icons/android-chrome-maskable-{size}x{size}.png"), str(branding / "foodie-maskable.svg")], check=True)
    subprocess.run(["rsvg-convert", "-o", str(branding / "foodie-social.png"), str(branding / "foodie-social.svg")], check=True)
    (public / "icons/safari-pinned-tab.svg").write_bytes((branding / "foodie-icon-mono.svg").read_bytes())
    subprocess.run(["magick", str(public / "icon.png"), "-define", "icon:auto-resize=48,32,16", str(public / "favicon.ico")], check=True)


if __name__ == "__main__":
    generate()
