"""16 EXIF frame themes, aspect-ratio canvas layout, and ImageMagick layer composer."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from PIL import Image

import logos
from lettering import Run, text_image

THEMES = {
    "strap",
    "simple",
    "one_line",
    "two_line",
    "shot_on_one_line",
    "shot_on_two_line",
    "film",
    "monitor",
    "lightroom",
    "just_frame",
    "cinemascope",
    "custom_one_line",
    "custom_two_line",
    "poster",
    "tip",
    "none",
}

ASPECT_RATIOS = {"free", "1:1", "4:5", "5:4", "3:4", "4:3", "2:3", "3:2", "16:9", "9:16"}


def _is_dark_hex(color: str) -> bool:
    r, g, b = (int(color[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 0.45


def resolve_theme_colors(job: dict[str, Any]) -> tuple[str, str, str, bool]:
    """Return (background_color, text_color, secondary_color, is_dark)."""
    app = job.get("appearance", "light")
    theme = job.get("theme", "strap")

    if app == "custom":
        bg = job["background_color"]
        fg = job["text_color"]
        sec = job["secondary_color"]
        return bg, fg, sec, _is_dark_hex(bg)
    if app == "dark":
        return "#171717", "#f4f4f4", "#bbbbbb", True
    if app == "auto":
        if theme == "monitor":
            return "#000000", "#ffffff", "#a8a8a8", True
        if theme == "lightroom":
            return "#1f1f1f", "#ffffff", "#b0b0b0", True
        if theme == "cinemascope":
            return "#000000", "#f2f2f2", "#999999", True
        if theme == "film":
            return "#000000", "#FFA500", "#FFD080", True
        if theme in ("poster", "tip"):
            return "#000000", "#ffffff", "#d8d8d8", True
        if theme == "simple":
            return "#ffffff", "#000000", "#999999", False
        return "#ffffff", "#000000", "#4f4f4f", False

    # Explicit "light" (preserves exact v0.1.0 color defaults)
    if theme == "cinemascope":
        return "#000000", "#f2f2f2", "#999999", True
    return "#ffffff", "#161616", "#555555", False


# Measured on the public EXIF Frame 0.4.102 Beta export, in 4096-wide canvas units.
# Margins include the footer. Scale the frame around Lightroom's untouched body,
# instead of resizing the TIFF to fit into a fixed output width.
MARGINS = {  # left, top, right, bottom
    "just_frame": (100, 100, 100, 100),
    "simple": (100, 100, 100, 400),
    "strap": (0, 0, 0, 300),
    "one_line": (100, 100, 100, 250),
    "two_line": (100, 100, 100, 350),
    "custom_one_line": (100, 100, 100, 250),
    "custom_two_line": (100, 100, 100, 350),
    "shot_on_one_line": (0, 0, 0, 200),
    "shot_on_two_line": (50, 200, 50, 300),
    "monitor": (0, 0, 0, 100),
    "lightroom": (50, 50, 50, 150),
    "film": (0, 0, 0, 0),
}
INSIDE_THEMES = {"simple", "one_line", "two_line", "custom_one_line", "custom_two_line",
                 "shot_on_two_line", "monitor"}


def prepare_body_transform(
    body_w: int, body_h: int, aspect_ratio: str, no_crop: bool, theme: str,
) -> tuple[int, int, tuple[int, int, int, int] | None, bool]:
    """Effective size, source-pixel crop (left, top, width, height), pad flag."""
    if theme == "cinemascope":
        target = 2.35
    elif aspect_ratio == "free":
        return body_w, body_h, None, False
    else:
        rw, rh = map(int, aspect_ratio.split(":"))
        target = rw / rh

    # CinemaScope uses the integral pixels inside its 2.35:1 crop.
    if theme == "cinemascope" and not no_crop:
        if body_w * 20 > body_h * 47:
            eff_w, eff_h = max(1, body_h * 47 // 20), body_h
        else:
            eff_w, eff_h = body_w, max(1, body_w * 20 // 47)
    elif (body_w / body_h > target) == no_crop:
        eff_w, eff_h = body_w, max(1, round(body_w / target))
    else:
        eff_w, eff_h = max(1, round(body_h * target)), body_h
    if (eff_w, eff_h) == (body_w, body_h):
        return body_w, body_h, None, False
    if no_crop:
        return eff_w, eff_h, None, True
    box = ((body_w - eff_w) // 2, (body_h - eff_h) // 2, eff_w, eff_h)
    return eff_w, eff_h, box, False


def compute_canvas_geometry(
    job: dict[str, Any], eff_w: int, eff_h: int,
) -> tuple[int, int, int, int, int, int]:
    """Canvas dimensions, body position, footer height and horizontal text inset."""
    theme = job["theme"]
    if theme == "none":
        return eff_w, eff_h, 0, 0, 0, 0
    if theme == "cinemascope":
        bar = max(1, round(eff_w * 272 / 4096))
        return eff_w, eff_h + 2 * bar, 0, bar, bar, 0

    inside = job["padding_inside"] and theme in INSIDE_THEMES
    band = max(1, round(eff_w * job["band_percent"] / 100))
    padding = max(0, round(eff_w * job["padding_percent"] / 100))
    if theme in ("poster", "tip"):
        return eff_w, eff_h, 0, 0, band, padding
    if job["layout_mode"] == "reference":
        left, top, right, bottom = MARGINS[theme]
        overrides = job["margins"]
        left = overrides.get("left", left)
        top = overrides.get("top", top)
        right = overrides.get("right", right)
        bottom = overrides.get("bottom", bottom)
        scale = eff_w / (4096 if inside else (4096 - left - right))
        x, y, r, band = [round(v * scale) for v in (left, top, right, bottom)]
        if theme in ("strap", "shot_on_one_line"):
            padding = round(70 * scale)
        else:
            padding = x
        if inside:
            return eff_w, eff_h, 0, 0, min(eff_h, band), padding
        return eff_w + x + r, eff_h + y + band, x, y, band, padding

    if theme == "film":
        return eff_w, eff_h, 0, 0, band, padding
    if theme == "just_frame":
        return eff_w + 2 * padding, eff_h + 2 * padding, padding, padding, 0, padding
    if inside:
        return eff_w, eff_h, 0, 0, min(band, eff_h), padding
    if theme in ("strap", "shot_on_one_line", "monitor", "lightroom"):
        return eff_w, eff_h + band, 0, 0, band, padding
    return eff_w + 2 * padding, eff_h + band + 2 * padding, padding, padding, band, padding


def compose_logo(
    *,
    job: dict[str, Any],
    resolution: logos.LogoResolution,
    box_w: int,
    box_h: int,
    is_dark: bool,
    bg_color: str,
    text_color: str,
    secondary_color: str,
    work: Path,
    profile: Path,
    srgb: Path,
    run_fn: Callable[..., Any],
    image_info_fn: Callable[..., tuple[int, int, int, str, str]],
    magick: Path,
    warnings: list[str],
) -> tuple[Path, int, int] | None:
    """Render user PNG/SVG or built-in era SVG to a 16-bit profile-matched MIFF."""
    if box_w < 1 or box_h < 1 or resolution.logo_source in ("none", "text_fallback"):
        return None

    logo_source_args: list[str] | None = None
    rendered_miff = work / "logo.miff"
    png_staged = work / "logo_svg.png"

    if resolution.logo_source == "user_override" and resolution.user_logo_path is not None:
        user_path = resolution.user_logo_path
        if not user_path.is_file() or user_path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError("Logo must be an existing PNG or SVG smaller than 32 MiB")
        if user_path.suffix.lower() == ".svg":
            logos.rasterize_svg_to_png(
                user_path,
                box_w,
                box_h,
                is_dark=is_dark,
                style=job.get("logo_style", "brand"),
                text_color=text_color,
                background_color=bg_color,
                secondary_color=secondary_color,
                output_path=png_staged,
            )
            logo_source_args = ["PNG:" + str(png_staged) + "[0]", "-profile", str(srgb)]
        else:
            with user_path.open("rb") as stream:
                if stream.read(8) != b"\x89PNG\r\n\x1a\n":
                    raise ValueError("Logo must be a PNG image")
            png_src = "PNG:" + str(user_path) + "[0]"
            lw, lh, _, logo_profiles, _ = image_info_fn(magick, png_src)
            if lw > 32768 or lh > 32768 or lw * lh > 32_000_000:
                raise ValueError("Logo exceeds supported dimensions")
            logo_source_args = [png_src]
            if "icc" not in logo_profiles.lower():
                logo_source_args.extend(["-profile", str(srgb)])
                warnings.append("Untagged logo assumed sRGB")
    elif resolution.logo_source == "builtin_svg" and resolution.svg_path is not None:
        logos.rasterize_svg_to_png(
            resolution.svg_path,
            box_w,
            box_h,
            is_dark=is_dark,
            style=job.get("logo_style", "brand"),
            text_color=text_color,
            background_color=bg_color,
            secondary_color=secondary_color,
            output_path=png_staged,
        )
        logo_source_args = ["PNG:" + str(png_staged) + "[0]", "-profile", str(srgb)]

    if logo_source_args is None:
        return None

    run_fn(
        magick,
        [
            *logo_source_args,
            "-profile",
            str(profile),
            "+profile",
            "!icc,*",
            "-resize",
            f"{box_w}x{box_h}",
            "-depth",
            "16",
            str(rendered_miff),
        ],
    )
    lw, lh, *_ = image_info_fn(magick, str(rendered_miff))
    return rendered_miff, lw, lh


def build_theme_layers(
    *,
    job: dict[str, Any],
    canvas_w: int,
    canvas_h: int,
    eff_w: int,
    eff_h: int,
    offset_x: int,
    offset_y: int,
    band: int,
    padding: int,
    bg_color: str,
    text_color: str,
    secondary_color: str,
    is_dark: bool,
    texts: list[str],
    values: dict[str, str],
    brand: str,
    resolution: logos.LogoResolution,
    work: Path,
    profile: Path,
    srgb: Path,
    run_fn: Callable[..., Any],
    image_info_fn: Callable[..., tuple[int, int, int, str, str]],
    magick: Path,
    warnings: list[str],
) -> list[str]:
    """Composite prepared sRGB glyphs and color-managed marks onto the Q16 body."""
    args: list[str] = []
    theme = job["theme"]
    if theme in ("none", "just_frame", "cinemascope"):
        return args
    if band == 0 and theme not in ("film", "poster", "tip"):
        return args

    reference = job["layout_mode"] == "reference"
    inside = job["padding_inside"] and theme in INSIDE_THEMES
    defaults = job["default_templates"] and reference
    size_scale = canvas_w / 4096
    font_scale = (job["font_percent"] / 1.65) if reference else job["font_percent"] * 40.96 / 70
    align = job["text_align"]
    shadow = job["shadow_size"] * size_scale
    if theme in ("poster", "tip") and job["shadow_size"] == 0:
        shadow = 6 * size_scale
    footer = eff_h - band if inside else offset_y + eff_h
    right_pad = (canvas_w - eff_w - offset_x if reference and not inside
                 and theme not in ("strap", "shot_on_one_line") else padding)
    if reference and inside:
        right_pad = round(job["margins"].get("right", MARGINS[theme][2]) * size_scale)
    usable = canvas_w - padding - right_pad
    fg, muted = text_color, secondary_color
    if inside and theme != "monitor" and job["appearance"] == "auto":
        fg, muted = "#ffffff", "#eeeeee"
        shadow = max(shadow, 3 * size_scale)

    def px(units: float) -> int:
        return round(units * size_scale)

    def paint(image: Image.Image, x: int, y: int) -> None:
        # A single tight layer per text slot keeps large TIFFs out of Pillow.
        path = work / f"ink-{len(args)}.png"
        image.save(path, compress_level=1)
        args.extend(["(", "PNG:" + str(path), "-profile", str(srgb), "-profile", str(profile),
                     ")", "-compose", "Over", "-gravity", "NorthWest",
                     "-geometry", f"{x:+d}{y:+d}", "-composite"])

    def prepare(text: str | list[Run], width: int, height: int, *,
                size: float = 70, color: str = fg, weight: str = "Light",
                alignment: str = "center") -> Image.Image | None:
        if isinstance(text, str):
            lines = [[Run(t, color, weight)] for t in text.splitlines()]
        else:
            lines = [text]
        return text_image(job, lines, size * size_scale * font_scale, width, height,
                          alignment, shadow, warnings)

    def write(text: str | list[Run], x: int, cy: int, width: int, height: int, *,
              size: float = 70, color: str = fg, weight: str = "Light",
              alignment: str = "center") -> None:
        layer = prepare(text, width, height, size=size, color=color, weight=weight, alignment=alignment)
        if layer is None:
            return
        if alignment == "center":
            x += (width - layer.width) // 2
        elif alignment == "right":
            x += width - layer.width
        paint(layer, x, cy - layer.height // 2)

    def logo(width: int, height: int, right: int, center_y: int, *, from_left: bool = False) -> int:
        if min(width, height) < 1 or resolution.logo_source == "none":
            return 0
        if resolution.logo_source == "text_fallback":
            # Measure the fallback as part of the cluster, just like a vector.
            layer = prepare(resolution.brand_name or brand, width, height, size=100, weight="Medium")
            if layer is None:
                return 0
            paint(layer, right if from_left else right - layer.width, center_y - layer.height // 2)
            return layer.width
        result = compose_logo(
            job=job, resolution=resolution, box_w=width, box_h=height,
            is_dark=is_dark, bg_color=bg_color, text_color=fg, secondary_color=muted,
            work=work, profile=profile, srgb=srgb, run_fn=run_fn, image_info_fn=image_info_fn,
            magick=magick, warnings=warnings,
        )
        if result is None:
            return 0
        path, lw, lh = result
        lx = right if from_left else right - lw
        ly = center_y - lh // 2
        args.extend(["(", str(path), ")", "-compose", "Over", "-gravity", "NorthWest",
                     "-geometry", f"{lx:+d}{ly:+d}", "-composite"])
        return lw

    def join(items: list[str], delimiter: str = " ") -> str:
        return delimiter.join(s.strip() for s in items if s.strip() and s.strip() != "—")

    make, model, lens = (values.get(k, "").strip() for k in ("make", "model", "lens"))
    camera = [make, model, lens]
    iso, focal, aperture, shutter = (values.get(k, "") for k in ("iso", "focal", "aperture", "shutter"))
    exposure = [
        "ISO" + iso if iso else "", focal + "mm" if focal and focal != "—" else "",
        "F" + aperture if aperture else "", shutter + "s" if shutter else "",
    ]
    divider = f" {job['divider']} " if job["divider"] else " "
    label = values.get("label", "")
    date = values.get("date", "")
    logo_width = round(canvas_w * job["logo_percent"] / 100)
    footer_center = footer + band // 2

    if theme == "strap":
        gap = max(1, px(70))
        line_width = max(1, px(4))
        left_top, left_bottom, right_top, right_bottom = (t.strip() for t in texts[:4])
        has_left = bool(left_top or left_bottom)
        cap = max(1, round(usable * (0.48 if has_left else 0.72)))
        row = max(1, round(band * (0.24 if reference else 0.34)))
        top = prepare(right_top, cap, row, weight="Medium", alignment="left")
        bottom = prepare(right_bottom, cap, row, color=muted, alignment="left")
        right_w = max(top.width if top else 0, bottom.width if bottom else 0)
        right_x = canvas_w - right_pad - right_w
        for i, layer in enumerate((top, bottom)):
            if layer is not None:
                # The reference flushes both rows to the right edge. Keep the
                # previous left-aligned cluster when percentage layout is chosen.
                dx = right_w - layer.width if reference else 0
                cy = footer_center + (row // 2 if i else -(row // 2))
                paint(layer, right_x + dx, cy - layer.height // 2)

        reserve = round(usable * 0.2) + gap if has_left else 0
        limit = right_x - padding - reserve - (2 * gap + line_width if right_w else 0)
        if limit < logo_width and resolution.logo_source != "none":
            warnings.append("Logo area reduced to retain space for metadata")
        logo_end = right_x - (2 * gap + line_width if right_w else 0)
        logo_h = max(1, round(band * (140 / 300 if reference else 0.68)))
        lw = logo(min(limit, logo_width), logo_h, logo_end, footer_center)
        if right_w and lw:
            line = Image.new("RGBA", (line_width, logo_h), muted)
            if reference:
                line.putalpha(105)
            paint(line, right_x - gap - line_width, footer_center - logo_h // 2)
        left_w = (logo_end - lw if lw else right_x) - padding - gap
        for i, value in enumerate((left_top, left_bottom)):
            write(value, padding, footer_center + (row // 2 if i else -(row // 2)), left_w, row,
                  color=muted if i else fg, weight="Light" if i else "Medium", alignment="left")

    elif theme == "simple":
        if defaults:
            title = [Run(make + (" " if model else ""), fg, "Bold"), Run(model, fg)]
            rows = [(title, 98, fg, 100), (join(exposure, divider), 199, muted, 50),
                    (date, 280, muted, 30), (label, 343, muted, 40)]
            for line, position, color, size in rows:
                write(line, padding, footer + round(band * position / 400), usable,
                      round(band * (0.27 if position == 98 else 0.15)), color=color, size=size)
        else:
            entries = [t for t in texts[:4] if t.strip()]
            if label:
                entries.append(label)
            write("\n".join(entries), padding, footer_center, usable, band)

    elif theme in ("one_line", "two_line", "custom_one_line", "custom_two_line", "shot_on_two_line"):
        if label and (offset_y or inside) and not theme.startswith("custom_"):
            header = offset_y if not inside else min(eff_h // 4, px(100))
            write(label, padding, header // 2, usable, header, color=muted, size=50)
        if theme == "shot_on_two_line":
            body = join(camera[:2])
            write("shot on " + body if body else "", padding, footer + band // 3, usable, band // 2,
                  size=80, weight="Medium")
            write(join(exposure, "    "), padding, footer + 2 * band // 3, usable, band // 3,
                  size=50, color=muted)
        else:
            if theme.startswith("custom_"):
                lines = texts[:2] if theme == "custom_two_line" else texts[:1]
            elif theme == "one_line":
                lines = [join(camera + exposure if defaults else texts[:4], divider)]
            else:
                lines = [join(camera if defaults else texts[2:4], divider),
                         join(exposure if defaults else texts[:2], divider)]
            for i, line in enumerate(lines):
                dy = (1 - 2 * i) * round(band * 0.135) if len(lines) == 2 else 0
                write(line, padding, footer_center - dy, usable,
                      round(band * (0.27 if len(lines) == 2 else 0.75)), alignment=align)

    elif theme == "shot_on_one_line":
        lw = 0
        if job["extra_logos"]:
            lw = logo(min(logo_width, round(usable * 0.16)), round(band * 0.75),
                      padding, footer_center, from_left=True)
        x = padding + (lw + px(50) if lw else 0)
        right = prepare(join(exposure, "  "), round(0.38 * usable), band, color=muted)
        end = canvas_w - right_pad
        if right is not None:
            end -= right.width
            paint(right, end, footer_center - right.height // 2)
        caption = join(camera)
        if caption:
            write([Run("Shot on  ", muted), Run(caption, fg, "Medium")],
                  x, footer_center, end - x - px(40), band, alignment="left")

    elif theme == "film":
        # The data back is anchored to the body, never to a padded edge.
        margin = min(px(100), eff_w // 8, eff_h // 8)
        step = min(px(100), max(1, (eff_h - 2 * margin) // 3))
        bottom = offset_y + eff_h - margin
        x = offset_x + margin
        left_w = round((eff_w - 2 * margin) * 0.65)
        right_w = eff_w - 2 * margin - left_w
        for idx, (first, unit, value) in enumerate((
                (job["artist"].strip() or date, "F", aperture),
                (join(camera[:2]), "SEC", shutter),
                (lens, "ISO", iso))):
            cy = bottom - (2 - idx) * step - step // 2
            write(first.upper(), x, cy, left_w, step, size=32 if idx == 0 else 44,
                  weight="Segment", alignment="left")
            if value:
                write([Run(unit + " ", fg, "Segment", 0.54), Run(value, fg, "Segment")],
                      x + left_w, cy, right_w, step, size=63, alignment="right")

    elif theme == "monitor":
        if inside and band:
            paint(Image.new("RGBA", (eff_w, band), bg_color), 0, footer)
        span = usable // 2 if job["compact"] else usable
        start = padding + (usable - span) // 2
        for i, value in enumerate((exposure[2], exposure[3], exposure[0], exposure[1])):
            center = start + round((i + 1) * span / 5)
            write(value, center - span // 10, footer_center, span // 5, band, weight="Medium")

    elif theme == "lightroom":
        left = join([exposure[i] for i in (0, 3, 2, 1)], "    ")
        side = round(usable * 0.26)
        write(left, padding, footer_center, side, band, size=50, alignment="left")
        write(join(camera, "    "), padding + side, footer_center, usable - 2 * side, band, size=50)
        write(date, canvas_w - right_pad - side, footer_center, side, band, size=50, alignment="right")

    elif theme == "poster":
        # Keep the five type levels; use real metadata instead of demo copy.
        content = [date, join(camera[:2]), lens, label or job["artist"].strip(),
                   texts[4] or join(exposure, "  ")] if defaults else texts
        scale = min(size_scale, eff_h / 1780)
        margin = px(150)
        lw = 0
        if job["extra_logos"]:
            lw = logo(min(logo_width, eff_w // 3), round(150 * scale),
                      eff_w - margin, eff_h - round(450 * scale))
        for i, (position, size, slot_h) in enumerate((
                (400, 80, 110), (575, 200, 225), (817, 200, 240),
                (-525, 150, 165), (-395, 80, 102))):
            cy = (eff_h if position < 0 else 0) + round(position * scale)
            width = eff_w - 2 * margin - (lw + margin if i >= 3 and lw else 0)
            write(content[i], margin - round(shadow * 1.8), cy, width, round(slot_h * scale),
                  size=size * scale / size_scale, weight="Light" if i in (0, 4) else "Medium", alignment="left")

    elif theme == "tip":
        scale = min(size_scale, eff_h / 1450)
        content = [label or "TIP", join(camera[:2]), lens, date] if defaults else texts
        if not job["hide_tip_text"]:
            for i, (position, size, slot_h, weight) in enumerate((
                    (248, 140, 174, "Bold"), (459, 120, 158, "Medium"),
                    (-386, 95, 115, "ExtraLight"), (-281, 95, 112, "ExtraLight"))):
                cy = (eff_h if position < 0 else 0) + round(position * scale)
                write(content[i], px(100), cy, eff_w - 2 * px(100), round(slot_h * scale),
                      size=size * scale / size_scale, weight=weight)
        for i, value in enumerate((exposure[2], exposure[3], exposure[0], exposure[1])):
            center = round((0.35 + 0.1 * i) * eff_w)
            write(value, center - eff_w // 20, eff_h - round(125 * scale),
                  eff_w // 10, round(110 * scale), size=60 * scale / size_scale, weight="Medium")

    return args
