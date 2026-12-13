# Third-party programs

The plug-in's original Lua and Python source is MIT licensed. The helper includes 93
vector marks across 61 brands and product lines, including derived and retained
variants. The [source manifest](https://github.com/yunhyok/lightroom-exif-frame/blob/v0.3.0/scripts/logo_sources.json)
lists each entry. Windows system fonts and custom user logos remain local.

Paths below are relative to the extracted `LightroomExifFrame.lrplugin` folder.
These generated runtime files are included in release ZIPs, not in the source
checkout. The ExifTool upstream test-image directory is omitted from the bundle.

| Component | Version / source | Included notices |
| --- | --- | --- |
| ImageMagick Q16 x64 | [7.1.2-32](https://github.com/ImageMagick/ImageMagick/releases/tag/7.1.2-32) | `bin/imagemagick/LICENSE.txt`, `NOTICE.txt` (including bundled delegate notices) |
| ExifTool | [13.59](https://github.com/exiftool/exiftool/tree/13.59), [official Windows packager](https://oliverbetz.de/pages/Artikel/ExifTool-for-Windows) | `bin/exiftool/exiftool_files` contains upstream licenses and Strawberry Perl notices |
| resvg / resvg-py | [0.5.0](https://github.com/linebender/resvg) | `bin/licenses/RESVG_PY.txt` (MPL-2.0 / MIT / Apache-2.0) |
| Pillow | [13.0.0](https://pypi.org/project/pillow/13.0.0/) | `bin/licenses/PILLOW.txt` |
| Barlow | [Google Fonts snapshot](https://github.com/google/fonts/tree/6d63f9ffb47704699f74fed2aa77f378bd908081/ofl/barlow) | ExtraLight, Light, Medium and Bold, SIL OFL 1.1 in `bin/assets/fonts/Barlow-OFL.txt` |
| DSEG14 Classic | [DSEG v0.46](https://github.com/keshikan/DSEG/releases/tag/v0.46) by Keshikan | Regular, SIL OFL 1.1 in `bin/assets/fonts/DSEG-LICENSE.txt` |
| CPython | [3.12](https://www.python.org/downloads/source/) | `bin/licenses/PYTHON.txt` includes the Python runtime and standard-library notices |
| OpenSSL (CPython dependency) | [3.x](https://github.com/openssl/openssl); exact build version in `bin/licenses/RUNTIME.txt` | `bin/licenses/OPENSSL.txt`, Apache 2.0; copyright The OpenSSL Project Authors and contributors |
| PyInstaller | [6.22.3](https://pyinstaller.org/) | `bin/licenses/PYINSTALLER.txt`; GPL with bootloader exception |

ImageMagick is copyright ImageMagick Studio LLC. ExifTool is copyright Phil
Harvey and is available under the same terms as Perl (Artistic License or GPL).
The Windows package also contains separate third-party dependencies; their
license notices are preserved. Upstream source releases are available from the
linked maintainers. The build uses the SHA-256-pinned official downloads recorded
in `scripts/fetch_vendor.py`.

The OpenSSL license text is preserved from the [3.5.4 source release](https://github.com/openssl/openssl/blob/openssl-3.5.4/LICENSE.txt).
See `bin/licenses/RUNTIME.txt` for the OpenSSL version used by the packaged Python runtime.

Adobe, Lightroom, camera brands, and their marks belong to their respective
owners. This project is independent and is not endorsed by those companies.
