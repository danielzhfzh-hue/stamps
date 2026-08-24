#!/usr/bin/env python3
"""Generate deterministic application icons from the seal renderers."""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from seal_common import bundled_font_path
from seal_assistant import DEFAULT_COLOR, render_seal
from simple_seal import render_name_seal


OUTPUT = ROOT / "assets" / "icons"
CANVAS = 1024


def icon_background(color):
    shadow = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rounded_rectangle((94, 112, 930, 948), radius=190, fill=(0, 0, 0, 76))
    shadow = shadow.filter(ImageFilter.GaussianBlur(34))

    icon = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    icon.alpha_composite(shadow)
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle((82, 78, 942, 938), radius=190, fill=color)
    draw.rounded_rectangle(
        (84, 80, 940, 936), radius=188, outline=(255, 255, 255, 150), width=8
    )
    return icon


def place_center(icon, seal, offset_y=0):
    position = (
        (CANVAS - seal.width) // 2,
        (CANVAS - seal.height) // 2 + offset_y,
    )
    icon.alpha_composite(seal, position)


def save_icon(image, name):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    image.save(OUTPUT / f"{name}.png", "PNG", optimize=True)
    image.save(
        OUTPUT / f"{name}.ico",
        "ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    image.save(
        OUTPUT / f"{name}.icns",
        "ICNS",
        sizes=[(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512), (1024, 1024)],
    )


def generate_simple_seal_icon():
    icon = icon_background((255, 249, 239, 255))
    seal = render_name_seal(
        {
            "name": "印",
            "font_path": bundled_font_path(),
            "line_width_mm": 7,
            "diameter_mm": 18,
            "shape": "circle",
            "rotation": -7,
            "color": DEFAULT_COLOR,
        },
        dpi=930,
        max_out=650,
    )
    place_center(icon, seal, offset_y=5)
    save_icon(icon, "SimpleSeal")


def generate_seal_assistant_icon():
    icon = icon_background((247, 248, 250, 255))
    seal = render_seal(
        {
            "department": "印",
            "name": "章",
            "year": 2026,
            "month": 8,
            "day": 24,
            "show_dept": True,
            "show_date": False,
            "double_circle": True,
            "diameter_mm": 18,
            "shape": "circle",
            "line_width_mm": 3,
            "era": "西暦",
            "bold": True,
            "italic": False,
            "color": DEFAULT_COLOR,
            "font_path": bundled_font_path(),
        },
        dpi=930,
        max_out=650,
    )
    place_center(icon, seal, offset_y=5)
    save_icon(icon, "SealAssistant")


def main():
    generate_simple_seal_icon()
    generate_seal_assistant_icon()


if __name__ == "__main__":
    main()
