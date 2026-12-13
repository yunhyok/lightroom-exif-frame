"""Measure, fit and draw small transparent frame layers. Never decode the photo here."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

import logos


@dataclass(frozen=True)
class Run:
    text: str
    color: str
    weight: str = "Light"
    scale: float = 1.0


@lru_cache(maxsize=64)
def _font(path: Path, pixels: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), pixels)


def _font_path(job: dict[str, Any], run: Run) -> Path:
    if job["theme_fonts"]:
        if run.weight == "Segment":
            if all(c in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz .:/-+()" for c in run.text):
                return logos._locate_dir("assets/fonts") / "DSEG14Classic-Regular.ttf"
        elif all(ord(c) <= 0xFF or c in "‐–—’“”•…∙" for c in run.text):
            return logos._locate_dir("assets/fonts") / f"Barlow-{run.weight}.ttf"
    return job["font_path"]


def text_image(job: dict[str, Any], lines: list[list[Run]], size: float, width: int, height: int,
               align: str, shadow: float, warnings: list[str]) -> Image.Image | None:
    """Size glyph ink (including italic slant) before compositing into a bounded slot."""
    if not any(run.text.strip() for line in lines for run in line):
        return None
    if width < 1 or height < 1:
        warnings.append("Text omitted: no space")
        return None
    if sum(len(run.text) for line in lines for run in line) > 8192 or len(lines) > 128:
        warnings.append("Text omitted: expanded template too long")
        return None
    paths = {run: _font_path(job, run) for line in lines for run in line if run.text}
    point = max(4.0, min(size, height * 1.8))
    slant = 0.21 if job["font_style"] == "italic" else 0
    # Shadows can spread into surrounding whitespace only. Never scale text to fit
    # a huge shadow or let blur cover a neighbouring row or the photo above a band.
    padding = min(max(0, round(shadow * 1.8)), width // 10, height // 8)
    for _ in range(8):
        factor = 3 if point < 24 else (2 if point < 80 else 1)
        if width * height * factor * factor > 25_000_000:
            factor = 1
        gap = round(point * 0.18 * factor)
        rows = []
        for line in lines:
            chunks = []
            x, top, bottom = 0, 0, 0
            for run in line:
                if not run.text:
                    continue
                face = _font(paths[run], max(1, round(point * factor * run.scale)))
                left, up, right, down = face.getbbox(run.text, anchor="ls")
                chunks.append((x - left, face, run))
                x += right - left
                top, bottom = min(top, up), max(bottom, down)
            rows.append((chunks, x, top, bottom))
        tw = max(row[1] for row in rows)
        th = sum(max(1, row[3] - row[2]) for row in rows) + gap * (len(rows) - 1)
        if not tw:
            return None
        ratio = min((width - 2 * padding) * factor / (tw + round(th * slant)),
                    (height - 2 * padding) * factor / th)
        if ratio >= 1.0:
            break
        if point <= 4:
            warnings.append("Text omitted: cannot fit without overlap")
            return None
        point = max(4.0, min(point - 0.3, point * ratio * 0.995))
    else:
        warnings.append("Text omitted: cannot fit without overlap")
        return None

    layer = Image.new("RGBA", (tw, th))
    draw = ImageDraw.Draw(layer)
    y = 0
    for chunks, row_width, up, down in rows:
        start = (tw - row_width) // 2 if align == "center" else tw - row_width if align == "right" else 0
        for x, face, run in chunks:
            color = (*ImageColor.getrgb(run.color), round(255 * job["text_alpha"]))
            draw.text((start + x, y - up), run.text, fill=color, font=face, anchor="ls")
        y += max(1, down - up) + gap
    if slant:
        dx = round(th * slant)
        layer = layer.transform((tw + dx, th), Image.Transform.AFFINE, (1, slant, -dx, 0, 1, 0),
                                resample=Image.Resampling.BICUBIC)
    if factor > 1:
        layer = layer.resize((max(1, round(layer.width / factor)), max(1, round(layer.height / factor))),
                             Image.Resampling.LANCZOS)
    if padding:
        image = Image.new("RGBA", (layer.width + 2 * padding, layer.height + 2 * padding))
        mask = Image.new("L", image.size)
        mask.paste(layer.getchannel("A"), (padding, padding))
        image.putalpha(mask.filter(ImageFilter.GaussianBlur(min(shadow, padding * 0.8))))
        image.alpha_composite(layer, (padding, padding))
        layer = image
    return layer
