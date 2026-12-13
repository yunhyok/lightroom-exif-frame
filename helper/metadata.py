"""Read Lightroom-rendered metadata and copy safe tags to framed images."""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import ctypes
from fractions import Fraction
from typing import Any


_DISPLAY_TAGS = {
    "make": ("Make",),
    "model": ("Model",),
    "lens": ("LensModel", "Lens"),
    "iso": ("ISO", "ISOSpeedRatings"),
    "aperture": ("FNumber", "ApertureValue"),
    "shutter": ("ExposureTime", "ShutterSpeedValue"),
    "focal": ("FocalLength",),
    "focal35": ("FocalLengthIn35mmFormat", "FocalLengthIn35mmFilm"),
    "date": ("DateTimeOriginal", "CreateDate", "DateCreated"),
}

_COPY_EXCLUDES = (
    "--MakerNotes:all", "--ICC_Profile", "--Orientation",
    "--ImageWidth", "--ImageHeight", "--ExifImageWidth", "--ExifImageHeight",
    "--PixelXDimension", "--PixelYDimension", "--ThumbnailImage", "--ThumbnailTIFF",
    "--PreviewImage", "--PreviewTIFF", "--JpgFromRaw", "--OtherImage",
    "--XMP-mwg-rs:RegionInfo", "--XMP-MP:RegionInfoMP", "--XMP-iptcExt:ImageRegion",
)
_IPTC_ENVELOPE_TAGS = {
    "ApplicationRecordVersion", "ARMIdentifier", "ARMVersion", "CodedCharacterSet",
    "DateSent", "Destination", "EnvelopeNumber", "EnvelopePriority", "EnvelopeRecordVersion",
    "FileFormat", "FileVersion", "ModelVersion", "RecordVersion", "ServiceIdentifier", "TimeSent",
}
_EXIFTOOL_FORMAT_CODE = re.compile(r"%[-+]?\d*[.:]?\d*[lu]?[dDfFeEtgso]")


def run_exiftool(exiftool: pathlib.Path, *args: str, cwd: pathlib.Path | None = None,
                 binary: bool = False) -> subprocess.CompletedProcess:
    """Run ExifTool through a UTF-8 argfile so Windows paths bypass the ACP."""
    # ExifTool recommends a UTF-8 -@ file on Windows because Unicode paths
    # passed directly on the command line are recoded through the active code page.
    filtered: list[str] = []
    skip_config_value = False
    for arg in args:
        if skip_config_value:
            if arg:
                raise ValueError("ExifTool configuration must remain disabled")
            skip_config_value = False
            continue
        if arg == "-config":
            skip_config_value = True
            continue
        if arg == "-config=":
            continue
        if "\n" in arg or "\r" in arg:
            raise ValueError("ExifTool arguments cannot contain line breaks")
        filtered.append(str(arg))
    if skip_config_value:
        raise ValueError("ExifTool configuration must remain disabled")

    executable_path = pathlib.Path(exiftool).resolve()
    executable = str(executable_path)
    runtime_dir = executable_path.parent / "exiftool_files"
    perl_executable = runtime_dir / "perl.exe"
    perl_script = runtime_dir / "exiftool"
    use_bundled_perl = perl_executable.is_file() and perl_script.is_file()
    env = os.environ.copy()
    env.update({"LANG": "C", "LC_ALL": "C"})
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": not binary,
        "check": False,
        "timeout": 180,
        "env": env,
    }
    if not binary:
        kwargs.update({"encoding": "utf-8", "errors": "replace"})
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

    # Feed a UTF-8 argument list on stdin. This avoids both Windows' active
    # code page for arguments and any temporary-file write beside a read-only
    # installed plugin. The bundled Perl entry point is ASCII and runs from
    # its own directory so its relative library lookup remains valid.
    launch_dir = runtime_dir if use_bundled_perl else (pathlib.Path(cwd).resolve() if cwd else None)
    if use_bundled_perl:
        command = [str(perl_executable), "exiftool", "-config", "", "-charset", "filename=UTF8", "-@", "-"]
    else:
        command = [executable, "-config", "", "-charset", "filename=UTF8", "-@", "-"]
    try:
        arg_input = "\n".join(filtered) + "\n"
        result = subprocess.run(command, input=arg_input if not binary else arg_input.encode("utf-8"),
                                cwd=launch_dir, **kwargs)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ExifTool timed out after 180 seconds") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"ExifTool failed ({result.returncode}): {detail or 'unknown error'}")
    diagnostics = f"{result.stdout}\n{result.stderr}"
    if "Warning: Error opening file" in diagnostics:
        raise RuntimeError(f"ExifTool could not open metadata source: {diagnostics.strip()}")
    return result


_run = run_exiftool


def _read(source: pathlib.Path, exiftool: pathlib.Path) -> dict[str, Any]:
    result = _run(exiftool, "-j", "-G1", "-a", "-s", "-struct", "-n", str(pathlib.Path(source).resolve()))
    try:
        data = json.loads(result.stdout)
        return data[0] if data else {}
    except (json.JSONDecodeError, TypeError, IndexError) as exc:
        raise RuntimeError(f"ExifTool returned invalid metadata for {source}") from exc


def _text(value: Any) -> str:
    if isinstance(value, (str, int, float)):
        return str(value).strip()
    if isinstance(value, list):
        return ", ".join(filter(None, (_text(item) for item in value)))
    return ""


def _value(tags: dict[str, Any], candidates: tuple[str, ...]) -> Any:
    for name in candidates:
        matches = [value for key, value in tags.items() if key.rsplit(":", 1)[-1] == name]
        for value in matches:
            if _text(value):
                return value
    return None


def read_display_metadata(source: pathlib.Path, exiftool: pathlib.Path) -> dict[str, str]:
    """Return only the fields allowed in the visible frame."""
    tags = _read(pathlib.Path(source), pathlib.Path(exiftool))
    result: dict[str, str] = {}
    for name, candidates in _DISPLAY_TAGS.items():
        value = _text(_value(tags, candidates))
        if value:
            if name == "shutter":
                try:
                    exposure = Fraction(value).limit_denominator(1_000_000)
                    if 0 < exposure < 1:
                        value = f"{exposure.numerator}/{exposure.denominator}"
                except (ValueError, ZeroDivisionError):
                    pass
            result[name] = value
    return result


def _regions(tags: dict[str, Any], width: int, height: int, body_width: int,
             body_height: int, offset_x: int, offset_y: int, *,
             crop_box: tuple[int, int, int, int] | None = None) -> tuple[dict[str, Any], list[str]]:
    """Intersect source rectangles with the crop before adding frame offsets."""
    left, top, crop_w, crop_h = crop_box if crop_box is not None else (0, 0, body_width, body_height)
    if (not all(type(n) is int for n in (left, top, crop_w, crop_h))
            or min(left, top, offset_x, offset_y) < 0 or min(crop_w, crop_h) <= 0
            or left + crop_w > body_width or top + crop_h > body_height
            or offset_x + crop_w > width or offset_y + crop_h > height):
        raise ValueError("Crop must fit the input TIFF and the visible body must fit the output")

    def transform(x: float, y: float, w: float, h: float, *, centered: bool) -> tuple[float, ...] | None:
        # MWG specifies a center point, Microsoft Photo an upper-left corner.
        if not (0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1):
            raise ValueError("Invalid region rectangle")
        x, y, w, h = x * body_width, y * body_height, w * body_width, h * body_height
        if centered:
            x -= w / 2
            y -= h / 2
        x0, y0 = max(left, x), max(top, y)
        x1, y1 = min(left + crop_w, x + w), min(top + crop_h, y + h)
        # Decimal coordinates can leave a rounding residue at a shared edge.
        if x1 - x0 <= 1e-9 or y1 - y0 <= 1e-9:
            return None
        x = (x0 + x1) / 2 if centered else x0
        y = (y0 + y1) / 2 if centered else y0
        return ((offset_x + x - left) / width, (offset_y + y - top) / height,
                (x1 - x0) / width, (y1 - y0) / height)

    changed: dict[str, Any] = {}
    warnings: list[str] = []
    for key, value in tags.items():
        is_mwg = key.endswith("mwg-rs:RegionInfo")
        is_microsoft = key.endswith("MP:RegionInfoMP")
        if not (is_mwg or is_microsoft):
            continue
        list_key = "RegionList" if is_mwg else "Regions"
        regions = value.get(list_key) if isinstance(value, dict) else None
        if not isinstance(regions, list) or (is_mwg and not isinstance(value.get("AppliedToDimensions"), dict)):
            warnings.append(f"Unsupported spatial metadata omitted: {key}")
            continue
        kept = []
        try:
            for region in regions:
                if is_mwg:
                    area = region["Area"]
                    fields = ("X", "Y", "W", "H")
                    if area["Unit"] != "normalized" or not all(type(area[k]) in (int, float) for k in fields):
                        raise ValueError("Expected normalized MWG coordinates")
                    rect = transform(*(area[k] for k in fields), centered=True)
                    if rect is not None:
                        kept.append({**region, "Area": {**area, **dict(zip(fields, rect))}})
                else:
                    x, y, w, h = map(float, region["Rectangle"].split(","))
                    rect = transform(x, y, w, h, centered=False)
                    if rect is not None:
                        kept.append({**region, "Rectangle": ",".join(map(str, rect))})
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            warnings.append(f"Unsupported spatial metadata omitted: {key}")
            continue
        if kept:
            changed[key] = {**value, list_key: kept}
            if is_mwg:
                changed[key]["AppliedToDimensions"] = {
                    **value["AppliedToDimensions"], "W": width, "H": height, "Unit": "pixel",
                }
    return changed, warnings


def _dimension_args(tags: dict[str, Any], width: int, height: int) -> list[str]:
    values: list[str] = []
    for key in tags:
        if key.endswith(":Orientation"):
            values.append(f"-{key}#=1")
        elif key.rsplit(":", 1)[-1] in ("ImageWidth", "ExifImageWidth", "PixelXDimension"):
            values.append(f"-{key}={width}")
        elif key.rsplit(":", 1)[-1] in ("ImageHeight", "ImageLength", "ExifImageHeight", "PixelYDimension"):
            values.append(f"-{key}={height}")
    return values


def _write_structures(exiftool: pathlib.Path, destination: pathlib.Path,
                      structures: dict[str, Any]) -> None:
    if not structures:
        return
    payload = [{"SourceFile": str(destination), **structures}]
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as stream:
        json.dump(payload, stream, ensure_ascii=False)
        temp_path = pathlib.Path(stream.name)
    try:
        _run(exiftool, "-struct", f"-j={temp_path}", "-overwrite_original", str(destination))
    finally:
        temp_path.unlink(missing_ok=True)


def _copy_webp_iptc(exiftool: pathlib.Path, source: pathlib.Path, destination: pathlib.Path,
                    source_tags: dict[str, Any], cwd: pathlib.Path | None = None) -> str | None:
    args_file = _iptc_args_file(exiftool)
    if not args_file.is_file():
        return "IPTC-to-XMP mapping skipped: ExifTool arg_files/iptc2xmp.args is missing"

    filtered: list[str] = []
    for line in args_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("-") and "<" in stripped:
            target = stripped[1:].split("<", 1)[0].strip()
            if any(key == target or key.startswith(target + "-") for key in source_tags):
                continue
        filtered.append(line)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".args", delete=False) as stream:
        stream.write("\n".join(filtered))
        args_path = pathlib.Path(stream.name)
    try:
        _run(exiftool, "-tagsFromFile", str(source), "-@", str(args_path),
             "-overwrite_original", str(destination), cwd=cwd)
    finally:
        args_path.unlink(missing_ok=True)
    return None


def _iptc_args_file(exiftool: pathlib.Path) -> pathlib.Path:
    path = exiftool.parent / "exiftool_files" / "arg_files" / "iptc2xmp.args"
    if not path.is_file():
        path = exiftool.parent / "arg_files" / "iptc2xmp.args"
    return path


def _warn_unmapped_iptc(args_file: pathlib.Path, tags: dict[str, Any]) -> list[str]:
    mapped = set()
    composite_sources = set()
    for line in args_file.read_text(encoding="utf-8").splitlines():
        if "<" in line:
            source = line.rsplit("<", 1)[1].strip()
            if source.startswith("IPTC:"):
                mapped.add(source.rsplit(":", 1)[-1])
            elif source.startswith("Composite:"):
                composite_sources.add(source.rsplit(":", 1)[-1])
    # These ExifTool composite fields are built from the paired IPTC date
    # and time fields, then copied by the pinned mapping file.
    if "DateTimeCreated" in composite_sources:
        mapped.update(("DateCreated", "TimeCreated"))
    if "DigitalCreationDateTime" in composite_sources:
        mapped.update(("DigitalCreationDate", "DigitalCreationTime"))
    return [
        f"WebP IPTC field not mapped to XMP: {key}"
        for key in tags
        if key.startswith("IPTC:")
        and key.rsplit(":", 1)[-1] not in mapped | _IPTC_ENVELOPE_TAGS
    ]


def _copy_metadata(source: pathlib.Path, copy_source: pathlib.Path, destination: pathlib.Path, *,
                   exiftool: pathlib.Path, format: str, width: int, height: int,
                   body_width: int, body_height: int, offset_x: int, offset_y: int,
                   copy_cwd: pathlib.Path | None = None, remove_person_info: bool = False,
                   crop_box: tuple[int, int, int, int] | None = None) -> list[str]:
    """Copy Lightroom-filtered metadata while keeping renderer pixels and ICC intact."""
    source, destination, exiftool = map(pathlib.Path, (source, destination, exiftool))
    if format not in {"jpg", "png", "webp"}:
        raise ValueError(f"Unsupported metadata format: {format}")
    if min(width, height, body_width, body_height) <= 0 or min(offset_x, offset_y) < 0:
        raise ValueError("Image and body dimensions must be positive and offsets non-negative")

    tags = _read(source, exiftool)
    if remove_person_info:
        structures, warnings = {}, []
    else:
        structures, warnings = _regions(tags, width, height, body_width, body_height, offset_x, offset_y,
                                       crop_box=crop_box)
    spatial = [key for key in tags if "Region" in key or key.endswith(":SubjectArea")]
    person_info = [key for key in tags if key.startswith("XMP-iptcExt:PersonInImage")]
    supported = set(structures)
    if not remove_person_info:
        for key in spatial:
            if key not in supported and key not in ("XMP-mwg-rs:RegionInfo", "XMP-MP:RegionInfoMP"):
                warnings.append(f"Unsupported spatial metadata omitted: {key}")

    excludes = list(_COPY_EXCLUDES)
    if remove_person_info:
        excludes.extend(f"--{key}" for key in person_info)
        excludes.extend(f"--{key}" for key in spatial)
    for key in spatial:
        if key not in supported:
            excludes.append(f"--{key}")

    if format == "webp":
        copy_groups = ["-EXIF:all", "-XMP"]
    else:
        copy_groups = ["-EXIF:all", "-XMP", "-IPTC:all"]

    # ExifTool does not copy IPTC's CodedCharacterSet with the IIM records.
    # With no marker, its fallback encoding can replace non-ASCII text while
    # writing. Re-encode copied IPTC strings as UTF-8 and mark the new record.
    charset_args = ["-IPTC:CodedCharacterSet=UTF8"] if format != "webp" and any(
        key.startswith("IPTC:") for key in tags
    ) else []

    copy_source = pathlib.Path(copy_source)
    if not copy_source.is_absolute() and copy_cwd is not None:
        copy_source = pathlib.Path(copy_cwd) / copy_source
    # Keep a generated Windows 8.3 alias intact: Path.resolve() would turn it
    # back into a long path that may contain ExifTool's %filename tokens.
    if not copy_source.is_absolute():
        copy_source = copy_source.absolute()
    _run(exiftool, "-tagsFromFile", str(copy_source), *copy_groups, *excludes, *charset_args,
         "-overwrite_original", str(destination))
    # Copying the XMP packet can carry the original lists even when excluded.
    # Clear them before writing the visible subset, including an empty subset.
    cleanup = [f"-{key}=" for key in spatial]
    if remove_person_info:
        cleanup.extend(f"-{key}=" for key in person_info)
    cleanup.extend(("-XMP-xmp:Thumbnails=", "-XMP-xmp:ThumbnailImage="))
    if cleanup:
        _run(exiftool, *cleanup, "-overwrite_original", str(destination))
    if format == "webp" and any(key.startswith("IPTC:") for key in tags):
        args_file = _iptc_args_file(exiftool)
        if args_file.is_file():
            warnings.extend(_warn_unmapped_iptc(args_file, tags))
        warning = _copy_webp_iptc(exiftool, copy_source, destination, tags)
        if warning:
            warnings.append(warning)
    dim_args = _dimension_args(tags, width, height)
    if dim_args:
        _run(exiftool, *dim_args, "-overwrite_original", str(destination))
    _write_structures(exiftool, destination, structures)
    return warnings


def copy_metadata(source: pathlib.Path, destination: pathlib.Path, *, exiftool: pathlib.Path,
                  format: str, width: int, height: int, body_width: int, body_height: int,
                  offset_x: int, offset_y: int, remove_person_info: bool = False,
                  crop_box: tuple[int, int, int, int] | None = None) -> list[str]:
    """Map regions from the full TIFF through an optional (left, top, width, height) crop.

    Offsets locate the visible rectangle's upper-left corner in the output.
    """
    source, destination, exiftool = (pathlib.Path(source).resolve(), pathlib.Path(destination).resolve(),
                                     pathlib.Path(exiftool).resolve())
    if "%" not in str(source):
        return _copy_metadata(source, source, destination, exiftool=exiftool, format=format, width=width,
                              height=height, body_width=body_width, body_height=body_height,
                              offset_x=offset_x, offset_y=offset_y, remove_person_info=remove_person_info,
                              crop_box=crop_box)
    def short_path(path: pathlib.Path) -> pathlib.Path | None:
        if os.name != "nt":
            return None
        buffer = ctypes.create_unicode_buffer(32768)
        length = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
        candidate = pathlib.Path(buffer.value) if length and length < len(buffer) else None
        return candidate if candidate and not _EXIFTOOL_FORMAT_CODE.search(str(candidate)) else None

    temp_root = pathlib.Path(tempfile.gettempdir())
    candidates = [temp_root]
    system_root = os.environ.get("SystemRoot")
    if system_root:
        candidates.append(pathlib.Path(system_root) / "Temp")
    temp_dir = None
    for parent in candidates:
        if not parent.is_dir():
            continue
        try:
            created = pathlib.Path(tempfile.mkdtemp(prefix="exiftool-source-", dir=parent))
        except OSError:
            continue
        if _EXIFTOOL_FORMAT_CODE.search(str(created)):
            safe = short_path(created)
            if safe is None:
                shutil.rmtree(created, ignore_errors=True)
                continue
            temp_dir = created
            temp_dir_for_exiftool = safe
        else:
            temp_dir = created
            temp_dir_for_exiftool = created
        break
    if temp_dir is None:
        raise RuntimeError("Could not create a temporary metadata source path without ExifTool filename-format codes")
    try:
        copy_source = temp_dir_for_exiftool / "metadata.tif"
        staged_source = temp_dir / "metadata.tif"
        shutil.copyfile(source, staged_source)
        return _copy_metadata(source, copy_source, destination, exiftool=exiftool, format=format, width=width,
                              height=height, body_width=body_width, body_height=body_height,
                              offset_x=offset_x, offset_y=offset_y,
                              remove_person_info=remove_person_info, crop_box=crop_box)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
