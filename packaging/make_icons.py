"""Genera packaging/assets/easytube.png y easytube.ico con Pillow.

Mismo diseño que src/easytube/gui/icon.py (flecha de descarga sobre un cuadrado
redondeado morado). Se dibuja a 4× y se reduce para que los bordes queden suaves.
Uso: python packaging/make_icons.py   (requiere: pip install pillow)
"""

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).parent / "assets"
SS = 8  # factor de sobremuestreo: el diseño es de 256 px, se dibuja a 2048


def _round_line(draw, points, width, fill):
    draw.line(points, fill=fill, width=width, joint="curve")
    r = width / 2
    for x, y in (points[0], points[-1]):
        draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def render(size: int = 512) -> Image.Image:
    big = 256 * SS
    s = SS

    # Degradado diagonal #8f82ff -> #5b47e0
    grad = Image.new("RGB", (big, big))
    a, b = (0x8F, 0x82, 0xFF), (0x5B, 0x47, 0xE0)
    px = grad.load()
    for y in range(0, big, 4):
        for x in range(0, big, 4):
            t = (x + y) / (2 * big)
            c = tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))
            for dy in range(4):
                for dx in range(4):
                    px[x + dx, y + dy] = c

    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((8 * s, 8 * s, 248 * s, 248 * s), radius=56 * s, fill=255)
    icon = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    icon.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(icon)
    w = 26 * s
    white = (255, 255, 255, 255)
    _round_line(d, [(128 * s, 58 * s), (128 * s, 150 * s)], w, white)
    _round_line(d, [(82 * s, 112 * s), (128 * s, 158 * s), (174 * s, 112 * s)], w, white)
    _round_line(d, [(70 * s, 196 * s), (186 * s, 196 * s)], w, white)
    return icon.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    img = render(512)
    img.save(OUT / "easytube.png")
    img.save(OUT / "easytube.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("Íconos generados en", OUT)
