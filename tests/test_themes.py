"""Independent layout measurements from EXIF Frame 0.4.102 Beta, 3:2 export at 4096px."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "helper"))
import formatting
import frame_helper
import lettering
import logos
import themes


class ReferenceLayoutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.metadata = dict(make="Canon", model="Canon EOS R5", lens="RF50mm F1.2 L USM", iso="400",
                             focal="50", focal35="50", aperture="2.8", shutter="1/250",
                             date="2025:06:21 14:35:10", artist="Catalog Name")

    def job(self, theme, **options):
        return frame_helper.validate(dict(schema_version=1, theme=theme, result_path=str(self.work / "result.json"),
                                          metadata=self.metadata, **options), inspect_only=True)

    def test_reference_exports_using_measured_photo_body(self):
        # Actual photo size inside each site export, final height, left and top edges.
        cases = {
            "strap": (4096, 2730, 3030, 0, 0),
            "none": (4096, 2730, 2730, 0, 0),
            "just_frame": (3896, 2597, 2797, 100, 100),
            "simple": (3896, 2597, 3097, 100, 100),
            "one_line": (3896, 2597, 2947, 100, 100),
            "two_line": (3896, 2597, 3047, 100, 100),
            "shot_on_one_line": (4096, 2730, 2930, 0, 0),
            "shot_on_two_line": (3996, 2664, 3164, 50, 200),
            "film": (4096, 2730, 2730, 0, 0),
            "monitor": (4096, 2730, 2830, 0, 0),
            "lightroom": (3996, 2664, 2864, 50, 50),
            "custom_one_line": (4096, 2730, 2730, 0, 0),
            "custom_two_line": (4096, 2730, 2730, 0, 0),
            "poster": (4096, 2730, 2730, 0, 0),
            "tip": (4096, 2730, 2730, 0, 0),
            "cinemascope": (4096, 2730, 2286, 0, 272),
        }
        self.assertEqual(set(cases), themes.THEMES)
        for theme, (width, height, total, x, y) in cases.items():
            w, h, box, pad = themes.prepare_body_transform(width, height, "free", False, theme)
            canvas = themes.compute_canvas_geometry(self.job(theme), w, h)
            self.assertEqual(canvas[:4], (4096, total, x, y), theme)
            self.assertFalse(pad)
            self.assertEqual(box, (0, 494, 4096, 1742) if theme == "cinemascope" else None)

    def test_non_uniform_margins_and_non_destructive_ratio_fit(self):
        job = self.job("simple", margins=dict(left=50, right=150, top=0, bottom=250))
        self.assertEqual(themes.compute_canvas_geometry(job, 3896, 2597)[:4], (4096, 2847, 50, 0))
        self.assertEqual(themes.compute_canvas_geometry(job, 1948, 1200)[:4], (2048, 1325, 25, 0))
        with self.assertRaises(ValueError):
            self.job("simple", margins={"left": -1})
        with self.assertRaises(ValueError):
            self.job("strap", margins={"bogus": 33})
        for theme in ("strap", "cinemascope"):
            for width, height in ((1080, 1920), (1800, 1200), (2560, 768)):
                w, h, box, pad = themes.prepare_body_transform(width, height, "4:5", True, theme)
                self.assertIsNone(box)
                self.assertGreaterEqual(w, width)
                self.assertGreaterEqual(h, height)
                self.assertTrue(pad)

    def layers(self, theme, **options):
        """Observe actual text/weight choices at the glyph boundary before rasterization."""
        job = self.job(theme, **options)
        warnings = []
        values, brand = formatting.resolve_display_values(job, Path(), warnings)
        texts = formatting.expand_templates([*job["templates"], job["poster_caption"]], values, omit_missing=True)
        w, h, x, y, band, padding = themes.compute_canvas_geometry(job, 4096, 2730)
        bg, fg, secondary, dark = themes.resolve_theme_colors(job)
        with patch.object(themes, "text_image", return_value=Image.new("RGBA", (12, 6))) as draw, \
                patch.object(themes, "compose_logo", return_value=(self.work / "mark", 100, 30)) as logo:
            themes.build_theme_layers(
                job=job, canvas_w=w, canvas_h=h, eff_w=4096, eff_h=2730, offset_x=x, offset_y=y,
                band=band, padding=padding, bg_color=bg, text_color=fg, secondary_color=secondary,
                is_dark=dark, texts=texts, values=values, brand=brand, resolution=logos.resolve_logo("Canon", "EOS R5"),
                work=self.work, profile=Path(), srgb=Path(), run_fn=None, image_info_fn=None,
                magick=Path(), warnings=warnings,
            )
        return ["".join(r.text for line in call.args[1] for r in line) for call in draw.call_args_list], logo.call_count

    def test_only_strap_shows_logo_by_default(self):
        for theme in themes.THEMES:
            self.assertEqual(self.layers(theme)[1], int(theme == "strap"), theme)
        for theme in ("shot_on_one_line", "poster"):
            self.assertEqual(self.layers(theme, extra_logos=True)[1], 1)
        self.assertEqual(self.layers("strap", margins={"bottom": 0})[1], 0)

    def test_text_order_and_custom_slots(self):
        for theme in ("poster", "tip"):
            self.assertTrue(themes.resolve_theme_colors(self.job(theme, appearance="dark"))[3])
            self.assertFalse(themes.resolve_theme_colors(self.job(theme, appearance="light"))[3])
        self.assertEqual(self.layers("monitor")[0], ["F2.8", "1/250s", "ISO400", "50mm"])
        self.assertEqual(self.layers("film")[0], ["2025/06/21 14:35:10", "F 2.8", "CANON EOS R5",
                                                 "SEC 1/250", "RF50MM F1.2 L USM", "ISO 400"])
        self.assertEqual(self.layers("lightroom")[0][0].split(), ["ISO400", "1/250s", "F2.8", "50mm"])
        self.assertEqual(self.layers("two_line", divider="·")[0],
                         ["Canon · EOS R5 · RF50mm F1.2 L USM", "ISO400 · 50mm · F2.8 · 1/250s"])
        self.assertEqual(self.layers("simple", label="@author")[0][-2:], ["2025/06/21 14:35:10", "@author"])
        slots = ["Tag", "Title", "First line", "Second line"]
        self.assertEqual(self.layers("tip", templates=slots)[0][:4], slots)
        self.assertEqual(self.layers("tip", hide_tip_text=True)[0], ["F2.8", "1/250s", "ISO400", "50mm"])
        self.assertEqual(self.layers("poster", templates=slots, poster_caption="{model}")[0], slots + ["EOS R5"])
        self.assertNotIn("Catalog Name", self.layers("poster")[0])
        self.assertEqual(self.layers("custom_two_line", templates=slots)[0], slots[:2])
        self.assertNotIn("—", "".join(self.layers("strap", show_exposure=False, date_notation="none")[0]))

    def test_missing_custom_logo_warns_and_resolves_to_bundled_mark(self):
        job = self.job("strap", logos={"canon": str(self.work / "missing.png")})
        warnings = []
        info = frame_helper._resolve_logo(job, Path(), warnings)
        self.assertEqual(info.logo_source, "builtin_svg")
        self.assertIn("Registered logo unavailable", warnings[0])

    def test_failure_cannot_write_result_over_an_input_or_font(self):
        for field in ("input_path", "source_path", "font_path", "output_path", "logos"):
            target = self.work / "untouched.json"
            target.write_bytes(b"untouched")
            job = {"schema_version": 1, "result_path": str(target),
                   field: {"canon": str(target)} if field == "logos" else str(target)}
            request = self.work / "request.json"
            request.write_text(json.dumps(job), encoding="utf-8")
            with patch.object(sys, "stderr"):
                self.assertEqual(frame_helper.main(["--job", str(request)]), 1)
            self.assertEqual(target.read_bytes(), b"untouched")

    def test_localized_dates_and_clipped_text_bounds(self):
        self.assertEqual(formatting.format_date("2024-04-08 오후 12:31:11.525"), "2024/04/08 12:31:11")
        self.assertEqual(formatting.format_date("2024-04-08 오전 12:01:00"), "2024/04/08 00:01:00")
        self.assertEqual(formatting.format_date("2024-04-08 2:04:38 PM"), "2024/04/08 14:04:38")
        self.assertEqual(formatting.format_date("2024-04-08", "en_date"), "Apr 8, 2024")
        self.assertEqual(formatting.canonical_brand("RICOH IMAGING COMPANY, LTD.", "K-3 Mark III"), "PENTAX")
        font = Path(os.environ.get("EXIF_FRAME_TEST_FONT", "C:/Windows/Fonts/malgun.ttf"))
        job = self.job("simple", font_style="italic", text_alpha=0.4, font_path=str(font))
        run = lettering.Run("Lightroom EXIF Frame", "#161616", "Bold")
        warnings = []
        image = lettering.text_image(job, [[run]], 70, 240, 45, "center", 0, warnings)
        self.assertTrue(image.getbbox())
        self.assertLessEqual(image.width, 240)
        self.assertLessEqual(image.height, 45)
        self.assertLess(image.getchannel("A").getextrema()[1], 180)
        self.assertFalse(warnings)
        self.assertEqual(lettering._font_path(job, lettering.Run("사진", "#000000")), font)
        self.assertIsNone(lettering.text_image(job, [[run]], 70, 4, 2, "center", 0, warnings))
        self.assertTrue(warnings)
