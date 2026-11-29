"""Validate offline gallery links and embedded assets without a browser install."""

import base64
from html.parser import HTMLParser
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_brand_gallery as gallery


class GalleryParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images, self.links, self.ids, self.tags = [], [], set(), []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        self.tags.append(tag)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "img":
            self.images.append(attrs)
        if "href" in attrs:
            self.links.append(attrs)


class GalleryTests(unittest.TestCase):
    def test_checked_in_gallery_matches_source(self):
        self.assertEqual((gallery.BRANDING / "index.html").read_text(), gallery.render())

    def test_images_embedded_and_accessible(self):
        parser = GalleryParser()
        parser.feed(gallery.render())
        source_bytes = {(gallery.BRANDING / name).read_bytes() for name, _ in gallery.ASSETS.values()}
        self.assertGreaterEqual(len(parser.images), 9)
        for image in parser.images:
            self.assertIn("alt", image)
            self.assertTrue(image["src"].startswith("data:image/"))
            self.assertIn(base64.b64decode(image["src"].split(",", 1)[1], validate=True), source_bytes)
        self.assertNotIn("script", parser.tags)
        self.assertNotIn("iframe", parser.tags)

    def test_navigation_and_all_downloads_are_portable(self):
        parser = GalleryParser()
        parser.feed(gallery.render())
        downloads = set()
        for link in parser.links:
            href = link["href"]
            if href.startswith("#"):
                self.assertIn(href[1:], parser.ids)
            else:
                self.assertTrue(href.startswith("data:image/"))
            if "download" in link:
                downloads.add(link["download"])
        self.assertEqual(len(downloads), 7)
        self.assertIn("foodie-logo.svg", downloads)
        self.assertIn("foodie-preview.png", downloads)

    def test_output_is_atomically_generated_without_side_files(self):
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as directory:
            path = Path(directory) / "foodie-images.html"
            size = gallery.write_gallery(path)
            self.assertEqual(size, path.stat().st_size)
            self.assertEqual(path.read_text(), gallery.render())
            self.assertEqual(list(Path(directory).iterdir()), [path])
            self.assertLess(size, 2 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
