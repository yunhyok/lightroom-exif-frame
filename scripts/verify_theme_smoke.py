"""Check actual 1800x1200 Lightroom test outputs without importing the frame helper."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess

from PIL import Image

# From the independent 4096px layout measurements, scaled to a native 1800px body.
# Each tuple is (output width, output height, content left, content top).
EXPECTED = {
    "strap": (1800, 1332, 0, 0), "simple": (1892, 1431, 46, 46),
    "one_line": (1892, 1362, 46, 46), "two_line": (1892, 1408, 46, 46),
    "shot_on_one_line": (1800, 1288, 0, 0), "shot_on_two_line": (1846, 1425, 23, 90),
    "film": (1800, 1200, 0, 0), "monitor": (1800, 1244, 0, 0),
    "lightroom": (1846, 1291, 23, 23), "just_frame": (1892, 1292, 46, 46),
    "cinemascope": (1800, 1005, 0, 120), "poster": (1800, 1200, 0, 0),
    "tip": (1800, 1200, 0, 0), "custom_one_line": (1800, 1200, 0, 0),
    "custom_two_line": (1800, 1200, 0, 0), "none": (1800, 1200, 0, 0),
}
OVERLAYS = {"film", "poster", "tip", "custom_one_line", "custom_two_line"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=root / "work/host-test/work/sdk-output")
    parser.add_argument("--magick", type=Path, default=os.environ.get("EXIF_FRAME_MAGICK", root / "vendor/imagemagick/magick.exe"))
    args = parser.parse_args()
    folder = args.directory.resolve()
    evidence = json.loads((folder / "evidence.json").read_text(encoding="utf-8"))
    require(evidence["status"] == "complete" and evidence["sections"] == 5, "Incomplete Lightroom run")
    rows = evidence["results"]
    expected = {("sRGB", key) for key in EXPECTED} | {("AdobeRGB", "strap"), ("ProPhotoRGB", "strap")}
    require(len(rows) == 18 and {(r["profile"], r["theme"]) for r in rows} == expected, "Missing cases")
    require(len({r["output"] for r in rows}) == 18, "Repeated output")

    def samples(path, crop):
        return subprocess.check_output([str(args.magick), str(path), "-crop", crop, "+repage", "-alpha", "off",
                                        "-depth", "16", "-endian", "LSB", "RGB:-"], timeout=60)

    profiles = {}
    for row in rows:
        theme = row["theme"]
        src = (folder / row["input"]).resolve()
        dst = (folder / row["output"]).resolve()
        require(src.parent == dst.parent == folder, "Escaped test folder")
        require(row["ok"] and not row["warnings"], f"{theme} reported warnings")
        width, height, x, y = EXPECTED[theme]
        require((row["width"], row["height"]) == (width, height), f"{theme} result size")
        with src.open("rb") as stream, Image.open(stream) as body, Image.open(dst) as image:
            require(body.size == (1800, 1200) and body.tag_v2[258] == (16, 16, 16), "Expected TIFF16")
            profile = body.info["icc_profile"]
            require(profile and image.info["icc_profile"] == profile, f"{theme} ICC changed")
            require(profiles.setdefault(row["profile"], profile) == profile, f"{theme} inconsistent profile")
            require(image.size == (width, height), f"{theme} file size")
            if theme == "strap":
                red = sum(r > g + 50 and r > b + 50 for r, g, b in
                          image.crop((900, 1200, 1800, 1332)).convert("RGB").get_flattened_data())
                require(row["brand"]["brand_id"] == "canon" and red > 300, "Missing Canon mark")
        with dst.open("rb") as stream:
            require(stream.read(26)[24:26] == b"\x10\x02", f"{theme} needs RGB PNG16")
        # Overlays intentionally change pixels. Compare a central stripe between the text blocks.
        body_h, source_y = (765, 217) if theme == "cinemascope" else (1200, 0)
        if theme in OVERLAYS:
            body_h, source_y, y = 180, 510, 510
            require(samples(src, "1800x1200+0+0") != samples(dst, "1800x1200+0+0"), f"{theme} absent")
        before = samples(src, f"1800x{body_h}+0+{source_y}")
        after = samples(dst, f"1800x{body_h}+{x}+{y}")
        require(before == after and len(before) == 1800 * body_h * 6, f"{theme} altered photo samples")
        print(row["profile"], theme, width, height, "ICC + RGB16 OK")
    require(len(set(profiles.values())) == 3, "Three distinct ICC profiles expected")
    print("All 18 outputs passed")


if __name__ == "__main__":
    main()
