"""Exercise every era in an extracted Windows plug-in, then inspect the saved footer pixels."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
BODY = (1536, 160)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", type=Path, default=ROOT / "LightroomExifFrame.lrplugin")
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "logo-exports")
    parser.add_argument("--workers", type=int, choices=range(1, 13), default=4)
    args = parser.parse_args()
    binary = args.plugin.resolve() / "bin"
    helper = binary / "frame-helper.exe"
    brands = json.loads((binary / "data/brands.json").read_text(encoding="utf-8"))["brands"]
    entries = [(b["id"], e["id"]) for b in brands for e in b["eras"]]
    if len(brands) != 61 or len(set(entries)) != 93:
        raise ValueError("Unexpected logo catalog")
    windir = Path(os.environ["SystemRoot"])
    icc = windir / "System32/spool/drivers/color/sRGB Color Space Profile.icm"
    font = windir / "Fonts/segoeui.ttf"
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in {"PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "PERL5LIB", "PERL5OPT", "PATH"}
           and not k.upper().startswith("EXIF_FRAME_")}
    env.update(PATH=str(windir / "System32"), MAGICK_THREAD_LIMIT="1")
    config = [(c, s) for c in ("light", "dark") for s in ("brand", "mono")]
    args.output.mkdir(parents=True, exist_ok=True)
    report = []
    with tempfile.TemporaryDirectory(prefix="EXIF Frame logos ") as temp:
        work = Path(temp)
        source = work / "fixture.tif"
        subprocess.run([str(binary / "imagemagick/magick.exe"), "-size", "1536x160", "gradient:#214369-#94a728",
                        "-depth", "16", "-profile", str(icc), str(source)], env=env, check=True, timeout=60)

        def render(case: tuple[str, str, str, str]) -> tuple[dict, Image.Image]:
            brand, era, appearance, style = case
            stem = "-".join(case)
            output, result, request = (work / (stem + ext) for ext in (".png", ".result.json", ".job.json"))
            job = dict(schema_version=1, input_path=str(source), output_path=str(output), result_path=str(result),
                       format="png", bit_depth=8, font_path=str(font), theme="strap", layout_mode="reference",
                       appearance=appearance, logo_mode="manual_era", manual_brand=brand, manual_era=era,
                       logo_style=style, templates=["", "", "", ""])
            request.write_text(json.dumps(job), encoding="utf-8")
            process = subprocess.run([str(helper), "--job", str(request)], cwd=work, env=env, timeout=180,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            response = json.loads(result.read_text(encoding="utf-8"))
            info = response.get("brand_info", {})
            if (process.returncode or not response["ok"] or response["warnings"] or
                    (info.get("brand_id"), info.get("era_id"), info.get("logo_source")) != (brand, era, "builtin_svg")):
                raise ValueError(f"{stem} failed: {response}")
            with Image.open(output) as image:
                if image.size != (1536, 272) or image.info.get("icc_profile") != icc.read_bytes():
                    raise ValueError(f"{stem} changed dimensions or profile")
                footer = image.crop((0, BODY[1], image.width, image.height)).convert("RGB")
            bg = "#ffffff" if appearance == "light" else "#171717"
            ink = ImageChops.difference(footer.convert("L"), Image.new("RGB", footer.size, bg).convert("L"))
            visible = ink.point(lambda v: 255 if v >= 45 else 0)
            bounds = visible.getbbox()
            count = visible.histogram()[255]
            if not bounds or count < 100:
                raise ValueError(f"{stem} too little visible ink ({count} px)")
            x0, y0, x1, y1 = bounds
            if x0 < 1350 or x1 > 1512 or y0 < 26 or y1 > 86 or x1 - x0 < 12 or y1 - y0 < 8:
                raise ValueError(f"{stem} misplaced, clipped or undersized mark: {bounds}")
            record = dict(brand=brand, era=era, appearance=appearance, style=style,
                          ink_pixels=count, footer_bounds=bounds)
            return record, footer.crop((1336, 0, 1536, 112))

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for appearance, style in config:
                bg, fg = ("#ffffff", "#161616") if appearance == "light" else ("#171717", "#f4f4f4")
                page = Image.new("RGB", (6 * 212, 16 * 118), bg)
                draw = ImageDraw.Draw(page)
                label = ImageFont.truetype(str(font), 14)
                cases = [(brand, era, appearance, style) for brand, era in entries]
                for i, (row, tile) in enumerate(pool.map(render, cases)):
                    report.append(row)
                    x, y = i % 6 * 212, i // 6 * 118
                    box = row["footer_bounds"]
                    mark = tile.crop((box[0] - 1340, 12, box[2] - 1332, 100))
                    page.paste(mark, (x + (212 - mark.width) // 2, y))
                    draw.text((x + 106, y + 95), row["brand"] + " " + row["era"], fill=fg, font=label, anchor="mm")
                    if (i + 1) % 20 == 0:
                        print(f"{len(report)}/372", flush=True)
                page.save(args.output / f"{style}-{appearance}.png")
                print(f"{appearance} {style}: {len(cases)} saved PNGs checked", flush=True)
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{len(report)} passed. Minimum visible pixels: {min(r['ink_pixels'] for r in report)}")


if __name__ == "__main__":
    main()
