"""Draw the FastTransfer icon (run once; outputs assets/fasttransfer.ico + .png)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 512
OUT = Path(__file__).resolve().parent.parent / "assets"


def rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return mask


def build() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    # Diagonal gradient background.
    gradient = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 255))
    pixels = gradient.load()
    for y in range(SIZE):
        for x in range(0, SIZE, 4):
            t = (x / SIZE + y / SIZE) / 2
            r = int(79 - 20 * t)
            g = int(155 - 45 * t)
            b = int(255 - 30 * t)
            for dx in range(4):
                if x + dx < SIZE:
                    pixels[x + dx, y] = (r, g, b, 255)

    image.paste(gradient, (0, 0), rounded_mask(SIZE, 112))

    draw = ImageDraw.Draw(image)
    white = (255, 255, 255, 255)

    # Up/right arrow.
    draw.rounded_rectangle([140, 186, 340, 232], radius=23, fill=white)
    draw.polygon([(320, 138), (320, 280), (420, 209)], fill=white)

    # Down/left arrow.
    draw.rounded_rectangle([172, 296, 372, 342], radius=23, fill=white)
    draw.polygon([(192, 248), (192, 390), (92, 319)], fill=white)

    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    image = build()
    image.save(OUT / "fasttransfer.png")
    image.save(
        OUT / "fasttransfer.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"wrote {OUT / 'fasttransfer.ico'}")
    print(f"wrote {OUT / 'fasttransfer.png'}")


if __name__ == "__main__":
    main()
