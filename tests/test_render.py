"""Real Q16/ExifTool checks; run: python -m unittest discover -s tests -p test_render.py -v."""
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "helper"))
import frame_helper as renderer


class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        magick = Path(os.environ.get("EXIF_FRAME_MAGICK", ROOT / "vendor/imagemagick/magick.exe"))
        exiftool = Path(os.environ.get("EXIF_FRAME_EXIFTOOL", ROOT / "vendor/exiftool/exiftool.exe"))
        if not magick.is_file() or not exiftool.is_file():
            raise unittest.SkipTest("Set EXIF_FRAME_MAGICK and EXIF_FRAME_EXIFTOOL to real tools")
        os.environ["EXIF_FRAME_MAGICK"], os.environ["EXIF_FRAME_EXIFTOOL"] = str(magick), str(exiftool)
        cls.magick, cls.exiftool = magick, exiftool
        color = Path(os.environ.get("WINDIR", "C:/Windows")) / "System32/spool/drivers/color"
        cls.srgb = color / "sRGB Color Space Profile.icm"
        cls.adobe, cls.prophoto = color / "AdobeRGB1998.icc", color / "ProPhoto.icm"
        cls.font = Path(os.environ.get("EXIF_FRAME_TEST_FONT", Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/malgun.ttf"))
        if not cls.srgb.is_file() or not cls.font.is_file():
            raise unittest.SkipTest("Tests require real sRGB ICC and Unicode font")

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="EXIF 프레임 검사 ")
        self.addCleanup(self.directory.cleanup)
        self.folder = Path(self.directory.name)
        self.width, self.height = 384, 256
        self.pixels = b"".join(struct.pack("<HHH", (i * 53 + 7) % 65536, (i * 97 + 11) % 65536, (i * 19 + 13) % 65536)
                               for i in range(self.width * self.height))
        raw = self.folder / "gradient.rgb"
        raw.write_bytes(self.pixels)
        self.input = self.folder / "Lightroom 렌더.tif"
        self.cmd(["-size", f"{self.width}x{self.height}", "-depth", "16", "-endian", "LSB", "RGB:" + str(raw), "-profile", str(self.srgb), str(self.input)])
        renderer.run(self.exiftool, ["-overwrite_original", "-Artist=Filtered Copyright", "-EXIF:Make=RICOH IMAGING COMPANY, LTD.", "-EXIF:Model=PENTAX K-3 Mark III", "-EXIF:ISO=1000", "-EXIF:FNumber=9", "-EXIF:ExposureTime=1/800", str(self.input)])
        self.job = dict(schema_version=1, input_path=str(self.input), output_path=str(self.folder / "완성.png"), result_path=str(self.folder / "result.json"),
                        format="png", bit_depth=16, color_space="sRGB", theme="strap", font_path=str(self.font),
                        metadata={"make": "RICOH IMAGING COMPANY, LTD.", "model": "PENTAX K-3 Mark III", "iso": "1000", "aperture": "9", "shutter": "1/800", "focal": "630", "focal35": "973", "lens": "HD PENTAX-D FA 150-450mm", "date": "2024/04/08 12:31:11"})

    def cmd(self, args, binary=False):
        return renderer.run(self.magick, args, binary=binary)

    def raw(self, image, crop=None, depth=16):
        args = [str(image)]
        if crop:
            args += ["-crop", crop, "+repage"]
        return self.cmd([*args, "-alpha", "off", "-depth", str(depth), "-endian", "LSB", "RGB:-"], True)

    def icc(self, image):
        return renderer.run(self.exiftool, ["-b", "-ICC_Profile", str(image)], binary=True)

    def test_rgb16_body_samples_and_profile_survive_frame(self):
        result = renderer.render(self.job)
        image = Path(result["output_path"])
        self.assertEqual((result["width"], result["height"]), (384, 284))
        self.assertEqual(self.raw(image, "384x256+0+0"), self.pixels)
        self.assertEqual(image.read_bytes()[24:26], bytes([16, 2]))  # PNG IHDR depth and RGB type.
        self.assertEqual(self.icc(image), self.icc(self.input))
        tags = json.loads(renderer.run(self.exiftool, ["-j", "-Artist", str(image)]))[0]
        self.assertEqual(tags["Artist"], "Filtered Copyright")

    def test_person_privacy_flag_preserves_normal_keywords_and_pixels(self):
        renderer.run(self.exiftool, ["-overwrite_original", "-XMP-iptcExt:PersonInImage=SDK Synthetic Person",
                                    "-XMP-dc:Subject=SDK Synthetic Person", str(self.input)])
        self.job["remove_person_info"] = "true"
        with self.assertRaisesRegex(ValueError, "remove_person_info must be boolean"):
            renderer.render(self.job)
        self.job.pop("remove_person_info")
        regular = renderer.render(self.job)
        tags = json.loads(renderer.run(self.exiftool, ["-j", "-PersonInImage", str(regular["output_path"])]))[0]
        self.assertEqual(tags["PersonInImage"], "SDK Synthetic Person")
        self.job["remove_person_info"] = True
        private = renderer.render(self.job)
        tags = json.loads(renderer.run(self.exiftool, ["-j", "-PersonInImage", "-Subject", "-Artist", str(private["output_path"])]))[0]
        self.assertNotIn("PersonInImage", tags)
        self.assertEqual(tags["Subject"], "SDK Synthetic Person")
        self.assertEqual(tags["Artist"], "Filtered Copyright")
        self.assertEqual(self.raw(private["output_path"], "384x256+0+0"), self.pixels)

    def test_none_and_numbered_output_are_atomic_no_overwrite(self):
        self.job["theme"] = "none"
        # Exercise a real alias even when NTFS short-name creation is disabled.
        (self.folder / "sub").mkdir()
        alias = self.folder / "sub" / ".."
        self.job["output_path"] = str(alias / "완성.png")
        first = Path(renderer.render(self.job)["output_path"])
        before = first.read_bytes()
        second = Path(renderer.render(self.job)["output_path"])
        self.assertEqual(first, alias / "완성.png")
        self.assertEqual(second, alias / "완성_1.png")
        self.assertNotEqual(first, second)
        self.assertEqual(first.read_bytes(), before)
        self.assertEqual(self.raw(first), self.pixels)
        self.assertEqual(self.raw(second), self.pixels)

    def test_destination_redirection_is_rejected_before_publish(self):
        # Simulate an existing file link without requiring elevated Windows
        # symlink privileges. The file and its parent resolve independently.
        original = Path.resolve
        redirected = self.folder / "another" / "redirected.png"
        for key in ("output_path", "result_path"):
            dest = Path(self.job[key])
            def resolve(path, *args, **kwargs):
                return redirected if path == dest else original(path, *args, **kwargs)
            with patch.object(Path, "resolve", resolve), self.assertRaisesRegex(ValueError, "cannot redirect"):
                renderer.validate(self.job)
            self.assertFalse(dest.exists())

    def test_simple_has_all_side_margins_and_correct_metadata_offsets(self):
        self.job["theme"] = "simple"
        self.job["layout_mode"] = "manual"
        with patch.object(renderer.metadata, "copy_metadata", wraps=renderer.metadata.copy_metadata) as copy:
            result = renderer.render(self.job)
        padding = round(384 * 1.7 / 100)
        self.assertEqual((result["width"], result["height"]), (384 + 2 * padding, 284 + 2 * padding))
        self.assertEqual(self.raw(result["output_path"], f"384x256+{padding}+{padding}"), self.pixels)
        self.assertEqual(copy.call_args.kwargs["offset_x"], padding)
        self.assertEqual(copy.call_args.kwargs["offset_y"], padding)
        self.assertEqual(copy.call_args.kwargs["body_width"], 384)
        self.job["padding_percent"] = 0
        zero = renderer.render(self.job)
        self.assertEqual((zero["width"], zero["height"]), (384, 284))
        self.assertEqual(self.raw(zero["output_path"], "384x256+0+0"), self.pixels)

    def test_source_equal_requested_output_is_preserved_and_numbered(self):
        self.job["theme"] = "none"
        first = Path(renderer.render(self.job)["output_path"])
        renderer.run(self.exiftool, ["-overwrite_original", "-Artist=Private Original Artist", str(first)])
        original = first.read_bytes()
        self.job["source_path"] = self.job["output_path"] = str(first)
        second = Path(renderer.render(self.job)["output_path"])
        self.assertNotEqual(first, second)
        self.assertEqual(first.read_bytes(), original)
        self.assertIn("Filtered Copyright", renderer.run(self.exiftool, ["-Artist", str(second)]))

    def test_lossless_webp_matches_prepared_srgb8(self):
        self.job.update(theme="none", bit_depth=8)
        png = Path(renderer.render(self.job)["output_path"])
        self.job.update(format="webp", output_path=str(self.folder / "무손실.webp"), lossless=True, quality=1)
        webp = Path(renderer.render(self.job)["output_path"])
        self.assertIn(b"VP8L", webp.read_bytes())
        self.assertEqual(self.raw(webp, depth=8), self.raw(png, depth=8))
        self.assertEqual(self.icc(webp), self.icc(self.input))

    def test_wide_gamut_png16_and_jpg_keep_profile(self):
        for space, profile in (("AdobeRGB", self.adobe), ("ProPhotoRGB", self.prophoto)):
            if not profile.is_file():
                self.skipTest(f"Real {space} ICC unavailable")
            rendered = self.folder / (space + ".tif")
            self.cmd([str(self.input), "+profile", "*", "-profile", str(profile), "-depth", "16", str(rendered)])
            self.job.update(input_path=str(rendered), color_space=space, output_path=str(self.folder / (space + ".png")), format="png", bit_depth=16)
            image = Path(renderer.render(self.job)["output_path"])
            self.assertEqual(self.icc(image), profile.read_bytes())
            self.assertEqual(self.raw(image, "384x256+0+0"), self.pixels)
            self.job.update(output_path=str(self.folder / (space + ".jpg")), format="jpg", bit_depth=8)
            jpg = Path(renderer.render(self.job)["output_path"])
            self.assertEqual(self.icc(jpg), profile.read_bytes())
            self.assertEqual(renderer.image_info(self.magick, str(jpg))[:3], (384, 284, 8))

    def test_preview_converts_wide_gamut_after_full_layout(self):
        if not self.adobe.is_file():
            self.skipTest("Adobe RGB profile unavailable")
        wide = self.folder / "wide.tif"
        self.cmd([str(self.input), "-profile", str(self.adobe), "-depth", "16", str(wide)])
        self.job.update(input_path=str(wide), color_space="AdobeRGB", preview=True, preview_max_size=192)
        result = renderer.render(self.job)
        image = Path(result["output_path"])
        self.assertEqual((result["width"], result["height"]), (192, 142))
        self.assertEqual(image.read_bytes()[24], 8)
        target = renderer.srgb_profile(self.magick)
        self.assertEqual(self.icc(image), target.read_bytes())
        self.job.update(preview=False, output_path=str(self.folder / "full-wide.png"))
        full = Path(renderer.render(self.job)["output_path"])
        reference = self.cmd([str(full), "-profile", str(target), "-resize", "192x192>", "-alpha", "off", "-depth", "8", "RGB:-"], True)
        self.assertEqual(self.raw(image, depth=8), reference)

    def test_korean_literal_text_logo_and_corrupt_logo_cleanup(self):
        logo = self.folder / "공식 로고.png"
        self.cmd(["-size", "80x20", "xc:none", "-fill", "red", "-draw", "rectangle 0,0 60,15", str(logo)])
        self.job.update(logos={"pentax": str(logo)}, templates=["@not-a-file %[fx:1/0] 100% 한글\n두 번째 줄", "날짜", "{make} {model}", "{lens}"])
        result = renderer.render(self.job)
        self.assertTrue(result["ok"])
        self.assertEqual(self.raw(result["output_path"], "384x256+0+0"), self.pixels)
        logo.write_bytes(b"not png")
        existing = set(self.folder.iterdir())
        with self.assertRaisesRegex(ValueError, "PNG"):
            renderer.render(self.job)
        self.assertEqual(existing, set(self.folder.iterdir()))

    def test_plain_brand_fallback_and_logo_percentage_change_visible_pixels(self):
        self.job["templates"] = ["", "", "", ""]
        brand = Path(renderer.render(self.job)["output_path"])
        area = self.raw(brand, "384x28+0+256", depth=8)
        original_metadata = self.job["metadata"]
        self.job["metadata"] = dict(original_metadata, make="", model="")
        no_brand = renderer.render(self.job)
        empty = self.raw(no_brand["output_path"], "384x28+0+256", depth=8)
        self.assertNotEqual(area, empty, "Canonical brand text was not drawn")
        self.job["metadata"] = original_metadata
        logo = self.folder / "registered-brand.png"
        self.cmd(["-size", "80x20", "xc:red", "-profile", str(self.srgb), str(logo)])
        self.job["logos"] = {"pentax": str(logo)}
        counts = []
        for percent in (6, 20):
            self.job["logo_percent"] = percent
            result = renderer.render(self.job)
            pixels = self.raw(result["output_path"], "384x28+0+256", depth=8)
            counts.append(sum(pixels[i] > 240 and pixels[i + 1] < 10 and pixels[i + 2] < 10 for i in range(0, len(pixels), 3)))
        self.assertGreater(counts[1], counts[0] * 2, "Logo control did not enlarge visible logo")

    def test_template_token_and_pentax_resolution(self):
        job = renderer.validate(self.job)
        warnings = []
        texts, brand = renderer.visible_text(job, self.exiftool, warnings)
        self.assertEqual(brand, "PENTAX")
        self.assertEqual(texts[0], "ISO1000 973mm F9 1/800s")
        self.assertEqual(texts[2], "PENTAX K-3 Mark III")
        job["focal_mode"] = "actual"
        self.assertIn("630mm", renderer.visible_text(job, self.exiftool, [])[0][0])
        job["metadata"]["artist"] = "Catalog Artist"
        job["templates"] = ["{focal}", "{artist}", "{make} {model}", "{lens}"]
        texts = renderer.visible_text(job, self.exiftool, [])[0]
        self.assertEqual(texts[0], "630")
        self.assertEqual(texts[1], "Catalog Artist")
        job["artist"] = "Override Artist"
        self.assertEqual(renderer.visible_text(job, self.exiftool, [])[0][1], "Override Artist")

    def test_webp_dimension_limit_fails_before_encoding(self):
        wide = self.folder / "too-wide.tif"
        self.cmd(["-size", "16384x2", "gradient:", "-profile", str(self.srgb), "-depth", "16", str(wide)])
        self.job.update(input_path=str(wide), theme="none", format="webp", bit_depth=8, output_path=str(self.folder / "too-wide.webp"))
        with self.assertRaisesRegex(ValueError, "16383"):
            renderer.render(self.job)
        self.assertFalse(Path(self.job["output_path"]).exists())

    def test_invalid_jobs_and_atomic_failure_result(self):
        for changes in ({"format": "webp", "color_space": "AdobeRGB", "bit_depth": 8},
                        {"format": "jpg", "bit_depth": 16}, {"quality": float("nan")},
                        {"background_color": "red;file"}, {"templates": ["one"]},
                        {"output_path": "relative.png"}, {"input_path": str(self.folder / "missing.tif")}):
            with self.assertRaises(ValueError):
                renderer.validate(dict(self.job, **changes))
        self.job["quality"] = 0
        jobfile = self.folder / "job.json"
        jobfile.write_text(json.dumps(self.job), encoding="utf-8-sig")
        self.assertEqual(renderer.main(["--job", str(jobfile)]), 1)
        result = json.loads(Path(self.job["result_path"]).read_text(encoding="utf-8"))
        self.assertFalse(result["ok"])
        self.assertFalse(Path(self.job["output_path"]).exists())
        self.job["result_path"] = str(self.folder / "missing" / "result.json")
        jobfile.write_text(json.dumps(self.job), encoding="utf-8")
        with patch.object(sys, "stderr", None):
            self.assertEqual(renderer.main(["--job", str(jobfile)]), 1)

    def test_all_16_themes_aspect_ratios_and_padding_inside(self):
        import themes as theme_mod
        for idx, name in enumerate(sorted(theme_mod.THEMES)):
            job = dict(
                self.job,
                theme=name,
                appearance="auto",
                label="SPRING 2026" if name in ("one_line", "two_line", "poster", "tip") else "",
                output_path=str(self.folder / f"theme_{idx}_{name}.jpg"),
                result_path=str(self.folder / f"theme_{idx}_{name}.json"),
                metadata={
                    "make": "EASTMAN KODAK COMPANY",
                    "model": "KODAK C875 ZOOM DIGITAL CAMERA",
                    "lens": "37-185mm",
                    "iso": "78",
                    "aperture": "2.8",
                    "shutter": "1/32",
                    "focal": "7.8",
                    "focal35": "37",
                    "date": "2026:01:11 02:47:03",
                },
            )
            res = renderer.render(job)
            self.assertTrue(res["ok"], name)
            self.assertTrue(Path(res["output_path"]).is_file(), name)
            self.assertGreater(res["width"], 0)
            self.assertGreater(res["height"], 0)
            self.assertEqual(res["brand_info"]["brand_id"], "kodak")
            self.assertEqual(res["brand_info"]["era_id"], "2006")

        # Cropped 1:1 -> square canvas + strap bottom band
        crop_job = dict(
            self.job, theme="strap", aspect_ratio="1:1", no_crop=False,
            output_path=str(self.folder / "crop_1_1.jpg"),
        )
        res_crop = renderer.render(crop_job)
        self.assertLess(res_crop["width"], 384)  # 256 square body + footer band
        self.assertEqual(res_crop["width"], 256)

        # Uncropped 1:1 with padding -> width=384, height=384 + strap band
        nocrop_job = dict(
            self.job, theme="strap", aspect_ratio="1:1", no_crop=True,
            output_path=str(self.folder / "nocrop_1_1.jpg"),
        )
        res_nocrop = renderer.render(nocrop_job)
        self.assertEqual(res_nocrop["width"], 384)
        self.assertGreater(res_nocrop["height"], 384)

        # padding_inside keeps canvas equal to effective body size
        inside_job = dict(
            self.job, theme="monitor", padding_inside=True, compact=True,
            output_path=str(self.folder / "inside_monitor.jpg"),
        )
        res_inside = renderer.render(inside_job)
        self.assertEqual((res_inside["width"], res_inside["height"]), (self.width, self.height))

    def test_date_notations_ratio_focal_overrides_toggles_and_visibility(self):
        import formatting
        base_meta = {
            "make": "NIKON CORPORATION",
            "model": "NIKON Z 8",
            "lens": "NIKKOR Z 50mm f/1.8 S",
            "iso": "100",
            "aperture": "1.8",
            "shutter": "1/500",
            "focal": "50",
            "focal35": "50",
            "date": "2026:01:11 02:47:03",
        }
        expected_dates = {
            "slash_datetime": "2026/01/11 02:47:03",
            "dash_datetime": "2026-01-11 02:47:03",
            "ko_datetime": "2026년 01월 11일 02시 47분",
            "ja_datetime": "2026年01月11日 02時47分",
            "slash_date": "2026/01/11",
            "dash_date": "2026-01-11",
            "ko_date": "2026년 01월 11일",
            "ja_date": "2026年01月11日",
            "en_date": "Jan 11, 2026",
            "none": "",
        }
        self.assertEqual(set(expected_dates), formatting.DATE_NOTATIONS)
        for notation, exp in expected_dates.items():
            job = renderer.validate(dict(self.job, date_notation=notation, focal_mode="ratio", crop_factor=1.5, metadata=base_meta))
            texts, brand = renderer.visible_text(job, self.exiftool, [])
            self.assertEqual(brand, "NIKON")
            self.assertIn("75mm", texts[0])
            self.assertEqual(texts[1], exp or "—")

        # Toggles + overrides
        masked = renderer.validate(dict(
            self.job,
            metadata=base_meta,
            show_make=False,
            show_lens=False,
            show_exposure=False,
            override_model="Z 8 Custom",
        ))
        texts_m, _ = renderer.visible_text(masked, self.exiftool, [])
        self.assertEqual(texts_m[0].strip(), "")
        self.assertEqual(texts_m[2], "Z 8 Custom")
        self.assertEqual(texts_m[3], "")

        # Regression: "ZOOM DIGITAL" in KODAK C875 must never trigger "OM DIGITAL" / "OM SYSTEM"
        self.assertEqual(renderer.canonical_brand("EASTMAN KODAK COMPANY", "KODAK C875 ZOOM DIGITAL CAMERA"), "KODAK")
        kodak_job = renderer.validate(dict(
            self.job,
            metadata={
                "make": "EASTMAN KODAK COMPANY",
                "model": "KODAK C875 ZOOM DIGITAL CAMERA",
                "iso": "80", "aperture": "2.8", "shutter": "1/30",
                "focal": "7.8", "focal35": "37", "date": "2026:01:11 02:47:03",
            },
        ))
        kodak_texts, kodak_brand = renderer.visible_text(kodak_job, self.exiftool, [])
        self.assertEqual(kodak_brand, "KODAK")
        self.assertEqual(kodak_texts[2], "KODAK C875 ZOOM DIGITAL CAMERA")

    def test_overwrite_collision_source_protection_inspect_and_svg_override(self):
        target = self.folder / "overwrite_me.jpg"
        target.write_bytes(b"stale content")
        ow_job = dict(self.job, format="jpg", bit_depth=8, output_path=str(target), collision_mode="overwrite")
        res = renderer.render(ow_job)
        self.assertEqual(Path(res["output_path"]).resolve(), target.resolve())
        self.assertTrue(target.read_bytes().startswith(b"\xff\xd8\xff"))

        # Source photo must never be overwritten even if collision_mode == "overwrite"
        bad_ow = dict(self.job, source_path=str(target), output_path=str(target), collision_mode="overwrite")
        with self.assertRaises(ValueError):
            renderer.validate(bad_ow)

        # CLI --inspect mode (no input_path needed)
        inspect_res = self.folder / "inspect_out.json"
        inspect_job = self.folder / "inspect_job.json"
        inspect_job.write_text(json.dumps({
            "schema_version": 1,
            "result_path": str(inspect_res),
            "logo_mode": "auto_era",
            "metadata": {"make": "EASTMAN KODAK COMPANY", "model": "KODAK C875 ZOOM DIGITAL CAMERA"},
        }), encoding="utf-8")
        self.assertEqual(renderer.main(["--inspect", str(inspect_job)]), 0)
        ins = json.loads(inspect_res.read_text(encoding="utf-8"))
        self.assertTrue(ins["ok"])
        self.assertEqual(ins["brand_info"]["brand_id"], "kodak")
        self.assertEqual(ins["brand_info"]["era_id"], "2006")

        # Custom SVG user override
        svg_override = self.folder / "user_badge.svg"
        svg_override.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 40"><rect width="120" height="40" rx="6" fill="#0077cc"/></svg>', encoding="utf-8")
        svg_job = dict(self.job, logos={"pentax": str(svg_override)}, output_path=str(self.folder / "svg_override.png"), format="png", bit_depth=8)
        svg_res = renderer.render(svg_job)
        self.assertEqual(svg_res["brand_info"]["logo_source"], "user_override")
        self.assertTrue(Path(svg_res["output_path"]).is_file())

    def test_strap_right_aligned_dynamic_cluster_and_no_stray_dash(self):
        sony_out = self.folder / "sony_strap_empty_lens.png"
        sony_job = dict(
            self.job,
            theme="strap",
            appearance="light",
            format="png",
            bit_depth=8,
            output_path=str(sony_out),
            metadata={
                "make": "SONY",
                "model": "DSC-P200",
                "lens": "",
                "iso": "100",
                "focal": "7.9",
                "focal35": "38",
                "aperture": "2.8",
                "shutter": "1/40",
                "date": "2026:11:21 13:48:15",
            },
        )
        sony_res = renderer.render(sony_job)
        self.assertTrue(sony_res["ok"])
        self.assertEqual(sony_res["brand_info"]["brand_id"], "sony")
        self.assertEqual(sony_res["brand_info"]["era_id"], "1973")

        band_w, band_h = 384, 28
        pixels = self.raw(sony_out, f"{band_w}x{band_h}+0+256", depth=8)

        def is_ink(x: int, y: int) -> bool:
            idx = (y * band_w + x) * 3
            return pixels[idx] < 240 or pixels[idx + 1] < 240 or pixels[idx + 2] < 240

        # Right cluster ([SONY] | [SONY DSC-P200]) must sit near the right edge, leaving center clear.
        right_edge_ink = any(is_ink(x, y) for y in range(band_h) for x in range(340, 380))
        self.assertTrue(right_edge_ink, "Right-aligned camera cluster was not flushed near right margin")
        center_ink = any(is_ink(x, y) for y in range(band_h) for x in range(155, 215))
        self.assertFalse(center_ink, "Center band unexpectedly occupied instead of keeping dynamic right-aligned gap")

        # At 384px wide the reference divider covers 13px of the 28px band.
        divider_cols = [
            x for x in range(250, band_w)
            if sum(1 for y in range(band_h) if is_ink(x, y)) == 13
        ]
        self.assertTrue(divider_cols, "Expected vertical divider between logo and right camera label")
        after_div = max(divider_cols) + 2
        # With empty lens, no secondary '—' dash may appear in the bottom half to the right of the divider.
        lower_right_ink = any(is_ink(x, y) for y in range(17, band_h) for x in range(after_div, band_w))
        self.assertFalse(lower_right_ink, "Stray secondary dash/text appeared below model when lens is empty")

        # 2-line Nikon case renders cleanly and does populate the lower-right sub-row beside the divider.
        nikon_out = self.folder / "nikon_strap_two_line.png"
        nikon_job = dict(
            sony_job,
            output_path=str(nikon_out),
            metadata={
                "make": "NIKON CORPORATION",
                "model": "NIKON Z 8",
                "lens": "NIKKOR Z 50mm f/1.8 S",
                "iso": "64",
                "focal": "50",
                "focal35": "50",
                "aperture": "1.8",
                "shutter": "1/500",
                "date": "2025:05:10 14:22:00",
            },
        )
        nikon_res = renderer.render(nikon_job)
        self.assertTrue(nikon_res["ok"])
        self.assertEqual(nikon_res["brand_info"]["brand_id"], "nikon")
        self.assertEqual(nikon_res["brand_info"]["era_id"], "2003")


if __name__ == "__main__":
    unittest.main()
