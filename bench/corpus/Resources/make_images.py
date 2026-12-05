"""Generates the asset catalog PNGs deterministically (Pillow). Run from this folder: python3 make_images.py

Swatch: 32x32 pt, a 4x4 checkerboard (teal / cream) with a red diagonal; the bottom-left corner carries
N small black squares for the N-x scale, so a screenshot shows which representation was picked.
AppIcon: 1024x1024 opaque, an orange disc on a dark green background.
"""
from PIL import Image, ImageDraw

TEAL, CREAM, RED, BLACK = (0, 128, 128), (250, 240, 215), (200, 30, 40), (0, 0, 0)


def swatch(scale: int) -> Image.Image:
    side = 32 * scale
    img = Image.new("RGB", (side, side), CREAM)
    d = ImageDraw.Draw(img)
    cell = side // 4
    for row in range(4):
        for col in range(4):
            if (row + col) % 2 == 0:
                d.rectangle([col * cell, row * cell, (col + 1) * cell - 1, (row + 1) * cell - 1], fill=TEAL)
    d.line([(0, 0), (side - 1, side - 1)], fill=RED, width=2 * scale)
    for i in range(scale):
        x = 2 * scale + i * 4 * scale
        d.rectangle([x, side - 5 * scale, x + 2 * scale - 1, side - 3 * scale - 1], fill=BLACK)
    return img


def icon() -> Image.Image:
    img = Image.new("RGB", (1024, 1024), (20, 70, 45))
    ImageDraw.Draw(img).ellipse([192, 192, 832, 832], fill=(245, 150, 30))
    return img


if __name__ == "__main__":
    for s, name in [(1, "swatch.png"), (2, "swatch@2x.png"), (3, "swatch@3x.png")]:
        swatch(s).save(f"Resources/Assets.xcassets/Swatch.imageset/{name}", optimize=True)
    icon().save("Resources/Assets.xcassets/AppIcon.appiconset/AppIcon.png", optimize=True)
