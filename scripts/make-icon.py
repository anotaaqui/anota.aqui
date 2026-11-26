"""Gera o icone .ico do anota.aqui a partir da marca."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "site" / "assets" / "anota.ico"
SCALE = 32
SIZE = 32 * SCALE


def main() -> int:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def rect(x0: float, y0: float, x1: float, y1: float, radius: float, fill) -> None:
        draw.rounded_rectangle(
            [round(x0 * SCALE), round(y0 * SCALE), round(x1 * SCALE), round(y1 * SCALE)],
            radius=round(radius * SCALE),
            fill=fill,
        )

    rect(0, 0, 32, 32, 9, "#16140f")
    rect(8, 9, 21, 11, 1, "#f7f3ea")
    rect(8, 14.5, 17, 16.5, 1, (247, 243, 234, 184))
    rect(8, 20, 14, 22, 1, (247, 243, 234, 107))
    draw.ellipse(
        [
            round((22.5 - 2.6) * SCALE),
            round((21.5 - 2.6) * SCALE),
            round((22.5 + 2.6) * SCALE),
            round((21.5 + 2.6) * SCALE),
        ],
        fill="#c4442a",
    )

    master = image.resize((256, 256), Image.LANCZOS)
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    master.save(TARGET, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print(f"icone: {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
