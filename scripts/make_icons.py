"""Draw the EDITH glasses icons for the web app (favicon, Apple touch, PWA).

Same mark as assets/edith-logo.svg: ice-blue (#3dc5ff) smart glasses on a
near-black rounded tile. Small sizes get thicker lines and no lens bars so the
glasses still read in a browser tab. Run: uv run python scripts/make_icons.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

PUBLIC = Path(__file__).resolve().parents[1] / "frontend" / "public"
BLUE, TILE = (61, 197, 255, 255), (5, 8, 11, 255)
LENS = [
    (14, 22),
    (162, 22),
    (184, 46),
    (170, 108),
    (140, 128),
    (46, 128),
    (14, 104),
    (4, 46),
]
W = 412  # glasses width in logo units; the right lens mirrors the left one


def _bridge(n: int = 12) -> list[tuple[float, float]]:
    """The quadratic curve M178 52 Q206 32 234 52."""
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * 178 + 2 * (1 - t) * t * 206 + t**2 * 234
        y = (1 - t) ** 2 * 52 + 2 * (1 - t) * t * 32 + t**2 * 52
        pts.append((x, y))
    return pts


def draw(size: int, small: bool) -> Image.Image:
    big = 1024  # draw large, then scale down smoothly
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, big - 1, big - 1), radius=int(big * 0.19), fill=TILE)
    width = 0.9 if small else 0.82  # share of the tile the glasses span
    s = big * width / W
    ox = (big - W * s) / 2
    oy = big / 2 - 75 * s  # vertical middle of the lenses (y 22..128)
    stroke = int(big * (0.075 if small else 0.035))

    def tf(pts):
        return [(ox + x * s, oy + y * s) for x, y in pts]

    for lens in (LENS, [(W - x, y) for x, y in LENS]):
        p = tf(lens)
        d.polygon(p, fill=(14, 38, 50, 255))  # 16% blue over the tile
        d.line([*p, p[0], p[1]], fill=BLUE, width=stroke, joint="curve")
    d.line(tf(_bridge()), fill=BLUE, width=stroke, joint="curve")
    if not small:
        for x0, x1 in ((36, 150), (262, 376)):
            d.line(
                tf([(x0, 78), (x1, 78)]),
                fill=(50, 160, 207, 255),  # 80% blue over the tile
                width=stroke * 2 // 3,
            )
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    draw(180, small=False).save(PUBLIC / "apple-touch-icon.png")
    draw(192, small=False).save(PUBLIC / "pwa-192x192.png")
    draw(512, small=False).save(PUBLIC / "pwa-512x512.png")
    ico = [draw(n, small=True) for n in (16, 32, 48, 64, 128, 256)]
    ico[-1].save(
        PUBLIC / "favicon.ico",
        sizes=[(i.width, i.height) for i in ico],
        append_images=ico[:-1],
    )
    print("icons written to", PUBLIC)


if __name__ == "__main__":
    main()
