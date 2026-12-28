"""Generate 4x supersampled, anti-aliased chibi PNG sprites for Kuro."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

S = 4  # 4x supersampling (560x560 -> 140x140 Lanczos)
W = 140 * S
H = 140 * S

COAT = (34, 31, 56, 255)
COAT_SHADE = (23, 20, 39, 255)
COAT_HIGHLIGHT = (56, 51, 88, 255)
OUTLINE = (16, 14, 28, 255)
INNER_EAR = (138, 92, 214, 255)
COLLAR = (126, 87, 194, 255)
GOLD = (255, 209, 102, 255)
GOLD_SHADE = (230, 168, 50, 255)
BLUSH = (255, 130, 169, 175)
WISP_CORE = (164, 255, 232, 255)
WISP_GLOW = (90, 240, 205, 165)
WHITE = (255, 255, 255, 255)
PINK = (255, 107, 157, 255)


def p(val: float) -> int:
    return int(round(val * S))


def draw_wisp(base: Image.Image, cx: float, cy: float, r: float) -> None:
    d = ImageDraw.Draw(base)
    # Crisp cel-shaded outer aura ring (avoids 1-bit transparency cutoff artifacts).
    d.ellipse(
        [p(cx - r * 1.45), p(cy - r * 1.45), p(cx + r * 1.45), p(cy + r * 1.45)],
        fill=(196, 255, 242, 255),
        outline=(110, 224, 200, 255),
        width=p(1.0),
    )
    d.ellipse(
        [p(cx - r), p(cy - r), p(cx + r), p(cy + r)],
        fill=WISP_CORE,
        outline=(45, 145, 130, 255),
        width=p(1.2),
    )
    d.ellipse([p(cx - r * 0.45), p(cy - r * 0.5), p(cx - r * 0.05), p(cy - r * 0.1)], fill=WHITE)


def _bezier_points(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    steps: int = 16,
) -> list[tuple[int, int]]:
    pts: list[tuple[int, int]] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        pts.append((p(x), p(y)))
    return pts


def draw_tail(d: ImageDraw.Draw, sway: float = 0.0) -> None:
    end = (22 + sway * 1.1, 61)
    scaled = _bezier_points((43, 104), (17 + sway * 0.6, 95), end)
    d.line(scaled, fill=OUTLINE, width=p(10.5), joint="curve")
    d.line(scaled, fill=COAT, width=p(7.0), joint="curve")
    tx, ty = end
    d.ellipse([p(tx - 5.2), p(ty - 5.2), p(tx + 5.2), p(ty + 5.2)], fill=OUTLINE)
    d.ellipse([p(tx - 3.5), p(ty - 3.5), p(tx + 3.5), p(ty + 3.5)], fill=COAT)
    d.ellipse([p(tx - 2.0), p(ty - 2.0), p(tx + 2.0), p(ty + 2.0)], fill=WISP_CORE)


def draw_standing_kuro(
    *,
    bob_y: float = 0.0,
    tail_sway: float = 0.0,
    blink: bool = False,
    happy: bool = False,
    walk_step: int = 0,
    wisp_offset: float = 0.0,
) -> Image.Image:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_wisp(img, 18, 46 + wisp_offset, 5.2)
    draw_wisp(img, 118, 36 - wisp_offset, 4.6)

    d = ImageDraw.Draw(img)
    draw_tail(d, sway=tail_sway)

    # Paws
    left_paw_y = 114 + bob_y - (5 if walk_step == 1 else 0)
    right_paw_y = 114 + bob_y - (5 if walk_step == 2 else 0)
    left_paw_x = 49 - (4 if walk_step == 1 else 0)
    right_paw_x = 77 + (4 if walk_step == 2 else 0)
    for px, py in ((left_paw_x, left_paw_y), (right_paw_x, right_paw_y)):
        d.rounded_rectangle(
            [p(px), p(py - 8), p(px + 11), p(py + 10)],
            radius=p(5),
            fill=COAT,
            outline=OUTLINE,
            width=p(2),
        )

    # Torso
    d.ellipse(
        [p(42), p(74 + bob_y), p(96), p(120 + bob_y)],
        fill=COAT,
        outline=OUTLINE,
        width=p(2.2),
    )
    # Soft chest shading
    d.chord(
        [p(45), p(82 + bob_y), p(93), p(118 + bob_y)],
        start=20,
        end=160,
        fill=COAT_SHADE,
    )

    # Ears
    d.polygon(
        [(p(43), p(50 + bob_y)), (p(44), p(14 + bob_y)), (p(68), p(36 + bob_y))],
        fill=COAT,
        outline=OUTLINE,
        width=p(2.2),
    )
    d.polygon(
        [(p(72), p(36 + bob_y)), (p(96), p(14 + bob_y)), (p(97), p(50 + bob_y))],
        fill=COAT,
        outline=OUTLINE,
        width=p(2.2),
    )
    d.polygon(
        [(p(48), p(43 + bob_y)), (p(49), p(23 + bob_y)), (p(63), p(38 + bob_y))],
        fill=INNER_EAR,
    )
    d.polygon(
        [(p(77), p(38 + bob_y)), (p(91), p(23 + bob_y)), (p(92), p(43 + bob_y))],
        fill=INNER_EAR,
    )

    # Chibi Head
    d.ellipse(
        [p(39), p(28 + bob_y), p(101), p(84 + bob_y)],
        fill=COAT,
        outline=OUTLINE,
        width=p(2.4),
    )
    # Forehead highlight
    d.arc(
        [p(47), p(32 + bob_y), p(93), p(54 + bob_y)],
        start=205,
        end=335,
        fill=COAT_HIGHLIGHT,
        width=p(2.2),
    )

    # Cheek blush
    d.ellipse([p(46), p(61 + bob_y), p(56), p(68 + bob_y)], fill=BLUSH)
    d.ellipse([p(84), p(61 + bob_y), p(94), p(68 + bob_y)], fill=BLUSH)

    # Golden crescent forehead crest
    d.arc(
        [p(63.5), p(35 + bob_y), p(76.5), p(48 + bob_y)],
        start=15,
        end=165,
        fill=GOLD,
        width=p(3.0),
    )

    # Eyes
    if happy:
        d.arc([p(51), p(49 + bob_y), p(63), p(61 + bob_y)], start=195, end=345, fill=GOLD, width=p(2.8))
        d.arc([p(77), p(49 + bob_y), p(89), p(61 + bob_y)], start=195, end=345, fill=GOLD, width=p(2.8))
    elif blink:
        d.line([(p(52), p(56 + bob_y)), (p(62), p(56 + bob_y))], fill=GOLD, width=p(2.4))
        d.line([(p(78), p(56 + bob_y)), (p(88), p(56 + bob_y))], fill=GOLD, width=p(2.4))
    else:
        for ex in (57, 83):
            d.ellipse([p(ex - 6.2), p(47 + bob_y), p(ex + 6.2), p(62 + bob_y)], fill=GOLD)
            d.ellipse([p(ex - 2.6), p(50 + bob_y), p(ex + 2.6), p(60 + bob_y)], fill=OUTLINE)
            d.ellipse([p(ex - 3.8), p(49 + bob_y), p(ex - 0.6), p(52.2 + bob_y)], fill=WHITE)
            d.ellipse([p(ex + 1.2), p(56.5 + bob_y), p(ex + 3.2), p(58.5 + bob_y)], fill=WHITE)

    # Cute ":3" cat mouth
    d.arc([p(64), p(62 + bob_y), p(70), p(68 + bob_y)], start=10, end=170, fill=(235, 224, 255, 255), width=p(1.6))
    d.arc([p(70), p(62 + bob_y), p(76), p(68 + bob_y)], start=10, end=170, fill=(235, 224, 255, 255), width=p(1.6))

    # Collar + Bell
    d.rounded_rectangle(
        [p(51), p(77 + bob_y), p(89), p(84 + bob_y)],
        radius=p(3),
        fill=COLLAR,
        outline=OUTLINE,
        width=p(1.8),
    )
    d.ellipse([p(65), p(79 + bob_y), p(75), p(89 + bob_y)], fill=GOLD, outline=OUTLINE, width=p(1.8))
    d.ellipse([p(67.2), p(80.8 + bob_y), p(69.8), p(83.2 + bob_y)], fill=WHITE)

    if happy:
        # Floating mini heart
        d.polygon(
            [(p(106), p(24)), (p(111), p(19)), (p(116), p(24)), (p(111), p(31))],
            fill=PINK,
            outline=OUTLINE,
            width=p(1.2),
        )

    out = img.resize((140, 140), Image.Resampling.LANCZOS)
    return out


def draw_sleep_kuro() -> Image.Image:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_wisp(img, 24, 72, 4.2)
    d = ImageDraw.Draw(img)

    # Curled body orb
    d.ellipse([p(30), p(78), p(110), p(122)], fill=COAT, outline=OUTLINE, width=p(2.4))
    d.chord([p(34), p(88), p(106), p(120)], start=15, end=165, fill=COAT_SHADE)
    # Tucked ears
    d.polygon([(p(48), p(84)), (p(52), p(66)), (p(66), p(78))], fill=COAT, outline=OUTLINE, width=p(2.0))
    d.polygon([(p(76), p(78)), (p(90), p(66)), (p(94), p(84))], fill=COAT, outline=OUTLINE, width=p(2.0))
    d.polygon([(p(52), p(82)), (p(55), p(71)), (p(63), p(79))], fill=INNER_EAR)
    d.polygon([(p(79), p(79)), (p(87), p(71)), (p(90), p(82))], fill=INNER_EAR)
    # Crescent & sleepy eyes
    d.arc([p(65), p(78), p(77), p(90)], start=15, end=165, fill=GOLD, width=p(2.6))
    d.arc([p(54), p(90), p(65), p(98)], start=15, end=165, fill=GOLD, width=p(2.2))
    d.arc([p(77), p(90), p(88), p(98)], start=15, end=165, fill=GOLD, width=p(2.2))
    d.ellipse([p(48), p(96), p(56), p(101)], fill=BLUSH)
    d.ellipse([p(86), p(96), p(94), p(101)], fill=BLUSH)

    return img.resize((140, 140), Image.Resampling.LANCZOS)


def main() -> None:
    out_dir = Path(__file__).resolve().parent.parent / "pets" / "kuro-neko-spirit" / "sprites"
    out_dir.mkdir(parents=True, exist_ok=True)

    frames = {
        "idle_0.png": draw_standing_kuro(bob_y=0, tail_sway=0, wisp_offset=-3),
        "idle_1.png": draw_standing_kuro(bob_y=1.2, tail_sway=4, blink=True, wisp_offset=3),
        "walk_0.png": draw_standing_kuro(bob_y=-1.0, tail_sway=-3, walk_step=1, wisp_offset=-2),
        "walk_1.png": draw_standing_kuro(bob_y=0.8, tail_sway=3, walk_step=2, wisp_offset=2),
        "happy_0.png": draw_standing_kuro(bob_y=-3.0, tail_sway=6, happy=True, wisp_offset=-4),
        "sleep_0.png": draw_sleep_kuro(),
    }
    for name, im in frames.items():
        im.save(out_dir / name, "PNG")
    print(f"Generated {len(frames)} PNG sprites in {out_dir}")


if __name__ == "__main__":
    main()
