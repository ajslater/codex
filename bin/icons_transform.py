#!/usr/bin/env python
"""Generate production icons from svg sources."""

import shutil
import subprocess
from pathlib import Path
from types import MappingProxyType

import resvg_py

TOP_PATH = Path(__file__).parent.parent
SRC_IMG_PATH = TOP_PATH / Path("img")
STATIC_IMG_PATH = TOP_PATH / Path("codex/static_src/img")
_COVER_RATIO = 1.5372233400402415
# The logo's own dark. A maskable icon must be opaque out to its corners: the
# launcher cuts the shape, and iOS paints anything transparent black.
_MASKABLE_BACKGROUND = '<rect width="512" height="512" fill="#1e1e1e" />\n'
# Every raster size each svg is rendered at.
ICONS = MappingProxyType(
    {
        "logo": ((32, 32), (192, 192), (512, 512)),
        "app-icon": ((180, 180), (192, 192), (512, 512)),
        "comic": ((165, round(165 * _COVER_RATIO)),),
        "publisher": (),
        "imprint": (),
        "series": (),
        "volume": (),
        "folder": (),
        "story-arc": (),
    }
)


def create_maskable_icon(input_path):
    """Create app-icon.svg, the maskable icon, from logo.svg by editing the XML."""
    with input_path.open("r") as f:
        lines = f.readlines()

    modified_lines = []
    for line in lines:
        modified_lines.append(line)
        if 'inkscape:label="logo"' in line:
            modified_lines.append('    transform="matrix(0.80,0,0,0.80,51.5,51.5)"\n')
        elif "</defs>" in line:
            modified_lines.append(_MASKABLE_BACKGROUND)

    output_path = SRC_IMG_PATH / "app-icon.svg"
    with output_path.open("w") as f:
        f.writelines(modified_lines)


def svg_to_png(input_path, output_path, width, height):
    """Render an svg to a png at the given dimensions."""
    png = resvg_py.svg_to_bytes(svg_path=str(input_path), width=width, height=height)
    output_path.write_bytes(bytes(png))


def transform_icon(name, sizes):
    """Transform svgs into optimized svgs and pngs."""
    svg_name = name + ".svg"
    input_svg_path = SRC_IMG_PATH / svg_name
    output_svg_path = STATIC_IMG_PATH / svg_name
    input_svg_mtime = input_svg_path.stat().st_mtime
    do_gen_svg = (
        not output_svg_path.exists()
        or output_svg_path.stat().st_mtime < input_svg_mtime
    )
    if do_gen_svg:
        if name == "logo":
            create_maskable_icon(input_svg_path)
            (SRC_IMG_PATH / "comic.svg").touch()
        shutil.copy(input_svg_path, output_svg_path)

    for width, height in sizes:
        output_png_name = f"{name}-{width}"
        output_png_path = STATIC_IMG_PATH / (output_png_name + ".png")
        output_webp_path = STATIC_IMG_PATH / (output_png_name + ".webp")
        do_gen_png = (
            not output_webp_path.exists()
            or output_webp_path.stat().st_mtime < input_svg_mtime
        )
        if do_gen_png:
            svg_to_png(input_svg_path, output_png_path, width, height)


def picopt():
    """Optimize output with picopt."""
    args = ("picopt", "-rtx", "SVG", "-c", "WEBP", STATIC_IMG_PATH)
    subprocess.run(args, check=False)  # noqa: S603


def main():
    """Create all icons."""
    for name, sizes in ICONS.items():
        transform_icon(name, sizes)
    picopt()


if __name__ == "__main__":
    main()
