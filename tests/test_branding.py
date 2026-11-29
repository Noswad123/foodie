"""Static checks for self-contained vector assets and their shipped PNG exports."""

from pathlib import Path
import struct
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1] / "branding"
NS = "{http://www.w3.org/2000/svg}"
ASSETS = ("foodie-logo.svg", "foodie-logo-dark.svg", "foodie-icon.svg", "foodie-icon-mono.svg")


class BrandingTests(unittest.TestCase):
    def test_svg_metadata_and_self_contained_geometry(self):
        allowed = {NS + name for name in ("svg", "title", "desc", "g", "path", "ellipse", "rect")}
        for name in ASSETS:
            with self.subTest(asset=name):
                raw = (ROOT / name).read_text(encoding="utf-8")
                self.assertNotIn("<!DOCTYPE", raw)
                self.assertNotIn("<!ENTITY", raw)
                svg = ET.fromstring(raw)
                self.assertEqual(svg.tag, NS + "svg")
                self.assertEqual(svg.get("role"), "img")
                ids = {element.get("id") for element in svg.iter() if element.get("id")}
                for reference in svg.get("aria-labelledby", "").split():
                    self.assertIn(reference, ids)
                self.assertTrue(svg.find(NS + "title").text.startswith("Foodie"))
                self.assertTrue(svg.find(NS + "desc").text)
                self.assertEqual(len(svg.get("viewBox").split()), 4)
                for element in svg.iter():
                    self.assertIn(element.tag, allowed)
                    self.assertFalse(any(key.lower().startswith("on") for key in element.attrib))
                    self.assertFalse(any("href" in key for key in element.attrib))

    def test_light_and_dark_wordmarks_have_identical_geometry(self):
        light = ET.parse(ROOT / "foodie-logo.svg").getroot()
        dark = ET.parse(ROOT / "foodie-logo-dark.svg").getroot()
        left, right = light.findall(NS + "g"), dark.findall(NS + "g")
        self.assertEqual(ET.tostring(left[0]), ET.tostring(right[0]))
        self.assertEqual(left[1].get("stroke"), "#142C38")
        self.assertEqual(right[1].get("stroke"), "#FFF8EA")
        self.assertEqual([(e.tag, e.attrib) for e in left[1]], [(e.tag, e.attrib) for e in right[1]])

    def test_drumstick_and_three_matching_sparkles_in_all_variants(self):
        shapes = []
        for name in ASSETS:
            with self.subTest(asset=name):
                svg = ET.parse(ROOT / name).getroot()
                self.assertIn("drumstick", svg.find(NS + "desc").text.lower())
                bone = svg.find(".//*[@data-part='bone']")
                meat = svg.find(".//*[@data-part='meat']")
                self.assertIsNotNone(bone)
                self.assertIsNotNone(meat)
                shapes.append((bone.get("d"), meat.get("d")))
                sparkles = svg.find(".//*[@data-part='sparkles']")
                self.assertEqual(len(sparkles), 3)
                self.assertEqual(len({path.get("d") for path in sparkles}), 1)
        self.assertEqual(len(set(shapes)), 1)

    def test_preview_references_only_adjacent_brand_assets(self):
        svg = ET.parse(ROOT / "preview.svg").getroot()
        references = [image.get("href") for image in svg.iter(NS + "image")]
        self.assertTrue(references)
        for reference in references:
            self.assertIn(reference, ASSETS)
            self.assertTrue((ROOT / reference).is_file())

    def test_png_exports_have_expected_dimensions(self):
        for name, dimensions in (("foodie-logo.png", (1120, 320)),
                                 ("foodie-icon.png", (512, 512)),
                                 ("preview.png", (1200, 800))):
            with self.subTest(asset=name):
                raw = (ROOT / name).read_bytes()
                self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(raw[12:16], b"IHDR")
                self.assertEqual(struct.unpack(">II", raw[16:24]), dimensions)
                self.assertLess(len(raw), 1024 * 1024)

    def test_wordmark_contrast_on_intended_surfaces(self):
        def luminance(color):
            channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
            return sum(a * b for a, b in zip(linear, (0.2126, 0.7152, 0.0722)))
        for foreground, background in (("#142C38", "#FFF8EA"), ("#FFF8EA", "#0B1D27")):
            light, dark = sorted((luminance(foreground), luminance(background)), reverse=True)
            self.assertGreater((light + 0.05) / (dark + 0.05), 7)


if __name__ == "__main__":
    unittest.main()
