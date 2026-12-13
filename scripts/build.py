"""Build the self-contained Windows Lightroom plug-in ZIP."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys
import zipfile
import importlib.metadata
import ssl

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.3.0"


def _copy_license(licenses: Path, package: str, filename: str) -> None:
    dist = importlib.metadata.distribution(package)
    for rel in dist.files or ():
        if rel.name.upper().startswith("LICENSE"):
            src = Path(dist.locate_file(rel))
            if src.is_file():
                shutil.copy2(src, licenses / filename)
                return
    raise FileNotFoundError(f"{package} LICENSE file not found in distribution metadata")


def main():
    subprocess.run([sys.executable, str(ROOT / "scripts/fetch_vendor.py")], check=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--noconsole",
                    "--paths", str(ROOT / "helper"), "--collect-all", "resvg_py",
                    "--name", "frame-helper", "--distpath", str(ROOT / "build/helper-dist"),
                    "--workpath", str(ROOT / "build/pyinstaller"), "--specpath", str(ROOT / "build"),
                    str(ROOT / "helper/frame_helper.py")], check=True, cwd=ROOT)
    bundle = ROOT / "LightroomExifFrame.lrplugin"
    binary = bundle / "bin"
    # Rebuild only the generated binary directory; never retain stale dependency files.
    if binary.exists():
        assert binary.resolve().parent == bundle.resolve() and binary.name == "bin"
        shutil.rmtree(binary)
    shutil.copytree(ROOT / "build/helper-dist/frame-helper", binary, dirs_exist_ok=True)
    shutil.copytree(ROOT / "helper/data", binary / "data", dirs_exist_ok=True)
    for asset in ("logos", "fonts"):
        shutil.copytree(ROOT / "helper/assets" / asset, binary / "assets" / asset, dirs_exist_ok=True)
    licenses = binary / "licenses"
    licenses.mkdir(exist_ok=True)
    _copy_license(licenses, "resvg-py", "RESVG_PY.txt")
    _copy_license(licenses, "pillow", "PILLOW.txt")
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if not python_license.is_file():
        python_license = Path(sys.base_prefix) / "LICENSE_PYTHON.txt"
    if not python_license.is_file():
        raise RuntimeError("Python runtime license not found")
    shutil.copy2(python_license, licenses / "PYTHON.txt")
    shutil.copy2(ROOT / "docs/licenses/OPENSSL.txt", licenses / "OPENSSL.txt")
    (licenses / "RUNTIME.txt").write_text(
        f"CPython {sys.version}\n{ssl.OPENSSL_VERSION}\n"
        "OpenSSL is copyright The OpenSSL Project Authors and contributors.\n"
        "https://github.com/openssl/openssl\n", encoding="utf-8")
    distribution = importlib.metadata.distribution("pyinstaller")
    for file in distribution.files or []:
        if str(file).endswith("licenses/COPYING.txt"):
            shutil.copy2(distribution.locate_file(file), licenses / "PYINSTALLER.txt")
    # The CLI frontends in the portable archive duplicate magick.exe; only magick is used.
    im = binary / "imagemagick"
    im.mkdir(exist_ok=True)
    for source in (ROOT / "vendor/imagemagick").iterdir():
        if source.is_file() and (source.suffix.lower() != ".exe" or source.name == "magick.exe"):
            shutil.copy2(source, im / source.name)
    shutil.copytree(ROOT / "vendor/exiftool", binary / "exiftool", dirs_exist_ok=True,
                    ignore=lambda directory, names: ["t"] if Path(directory).name == "exiftool_files" and "t" in names else [])
    shutil.copy2(ROOT / "LICENSE", bundle / "LICENSE.txt")
    shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", bundle / "THIRD_PARTY_NOTICES.md")
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    archive = output / f"Lightroom-EXIF-Frame-{VERSION}-Windows-x64.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zipped:
        for name in ("Diagnostics.lua", "Export.lua", "Frame.lua", "Info.lua", "Json.lua", "Manager.lua",
                     "LICENSE.txt", "THIRD_PARTY_NOTICES.md"):
            path = bundle / name
            zipped.write(path, path.relative_to(ROOT).as_posix())
        for path in sorted(binary.rglob("*")):
            if path.is_file():
                zipped.write(path, path.relative_to(ROOT).as_posix())
        for name in ("README.md", "LICENSE", "THIRD_PARTY_NOTICES.md"):
            zipped.write(ROOT / name, name)
        for path in sorted((ROOT / "docs").rglob("*")):
            if path.is_file():
                zipped.write(path, path.relative_to(ROOT).as_posix())
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    (output / "SHA256SUMS.txt").write_text(f"{checksum}  {archive.name}\n", encoding="utf-8")
    print(f"Built {archive.name}\nSHA-256 {checksum}")


if __name__ == "__main__":
    main()
