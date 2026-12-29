"""Refine sleep_0..sleep_3 on exact 56x56 pixel grid for smooth breathing without body ballooning."""

from __future__ import annotations

from pathlib import Path
from PIL import Image

GRID = 56
SCALE = 5

Z_COLOR = (112, 178, 232, 255)
Z_DARK = (72, 130, 186, 255)
BUBBLE_EDGE = (104, 175, 228, 255)
BUBBLE_FILL = (205, 239, 255, 255)
BUBBLE_SHINE = (255, 255, 255, 255)

Z_SMALL = [
    "1111",
    "0010",
    "0100",
    "1111",
]

Z_BIG = [
    "11111",
    "00010",
    "00100",
    "01000",
    "11111",
]


def to_56(im: Image.Image) -> Image.Image:
    return im.convert("RGBA").resize((GRID, GRID), Image.Resampling.NEAREST)


def to_280(im56: Image.Image) -> Image.Image:
    return im56.resize((GRID * SCALE, GRID * SCALE), Image.Resampling.NEAREST)


def draw_z(px, x0: int, y0: int, pattern: list[str], color: tuple[int, int, int, int]) -> None:
    for dy, row in enumerate(pattern):
        for dx, ch in enumerate(row):
            if ch == "1" and 0 <= x0 + dx < GRID and 0 <= y0 + dy < GRID:
                px[x0 + dx, y0 + dy] = color


def draw_bubble(px, cx: int, cy: int, size: int) -> None:
    """Draw a tiny pixel dream/sleep bubble near the nose (size 1=small, 2=medium)."""
    if size == 1:
        pts = [(0, 0), (1, 0), (0, 1), (1, 1)]
        for dx, dy in pts:
            if 0 <= cx + dx < GRID and 0 <= cy + dy < GRID:
                px[cx + dx, cy + dy] = BUBBLE_FILL if (dx == 0 and dy == 0) else BUBBLE_EDGE
        if 0 <= cx < GRID and 0 <= cy < GRID:
            px[cx, cy] = BUBBLE_SHINE
    else:
        shape = [
            "0110",
            "1321",
            "1221",
            "0110",
        ]
        palette = {"1": BUBBLE_EDGE, "2": BUBBLE_FILL, "3": BUBBLE_SHINE}
        for dy, row in enumerate(shape):
            for dx, ch in enumerate(row):
                if ch != "0" and 0 <= cx + dx < GRID and 0 <= cy + dy < GRID:
                    px[cx + dx, cy + dy] = palette[ch]


def lift_back_region(base56: Image.Image, x_start: int, x_end: int, y_min: int, y_max: int) -> Image.Image:
    """Subtly raise only the upper back curve by 1 art-pixel for gentle inhale breathing."""
    out = base56.copy()
    src = base56.load()
    dst = out.load()
    for x in range(x_start, x_end):
        # Find top opaque pixel in this column inside the back region
        top_y = None
        for y in range(y_min, y_max):
            if src[x, y][3] > 0:
                top_y = y
                break
        if top_y is None or top_y <= 2:
            continue
        # Lift the top 5 rows of the back dome by 1 art-pixel and fill seamlessly underneath
        lift_end = min(y_max, top_y + 6)
        for y in range(top_y, lift_end):
            dst[x, y - 1] = src[x, y]
        # Keep row lift_end - 1 filled with interior fur color (one row below outline)
        fill_src_y = min(y_max - 1, top_y + 2)
        if src[x, fill_src_y][3] > 0:
            dst[x, lift_end - 1] = src[x, fill_src_y]
    return out


def clear_rect(im56: Image.Image, x0: int, y0: int, x1: int, y1: int) -> None:
    px = im56.load()
    for y in range(max(0, y0), min(GRID, y1)):
        for x in range(max(0, x0), min(GRID, x1)):
            px[x, y] = (0, 0, 0, 0)


def shift_rect_y(im56: Image.Image, x0: int, y0: int, x1: int, y1: int, dy: int) -> None:
    if dy == 0:
        return
    src_copy = im56.copy()
    src = src_copy.load()
    dst = im56.load()
    for y in range(y0, y1):
        for x in range(x0, x1):
            dst[x, y] = (0, 0, 0, 0)
    for y in range(y0, y1):
        ny = y + dy
        if 0 <= ny < GRID:
            for x in range(x0, x1):
                if src[x, y][3] > 0:
                    dst[x, ny] = src[x, y]


def build_frames_for_pet(
    pet_dir: Path,
    *,
    back_range: tuple[int, int, int, int],
    old_z_box: tuple[int, int, int, int],
    z_anchor: tuple[int, int],
    nose_anchor: tuple[int, int],
    wisp_boxes: list[tuple[int, int, int, int]] | None = None,
) -> None:
    sprites_dir = pet_dir / "sprites"
    backup_src = pet_dir.parent.parent.parent / "brain" / "7e48e8ae-dff8-4fad-abe3-78201331557b" / "scratch" / "uploaded_zip6" / "pets" / pet_dir.name / "sprites" / "sleep_0.png"
    src_path = backup_src if backup_src.is_file() else (sprites_dir / "sleep_0.png")
    base56 = to_56(Image.open(src_path))
    clear_rect(base56, *old_z_box)

    inhale_56 = lift_back_region(base56, *back_range)

    frames_56: list[Image.Image] = []
    zx, zy = z_anchor
    nx, ny = nose_anchor

    for idx in range(4):
        if idx in (1, 2):
            frame = inhale_56.copy()
            if wisp_boxes:
                for bx in wisp_boxes:
                    shift_rect_y(frame, *bx, dy=-1)
        else:
            frame = base56.copy()

        px = frame.load()
        if idx == 0:
            draw_z(px, zx, zy, Z_SMALL, Z_DARK)
        elif idx == 1:
            draw_z(px, zx, zy, Z_SMALL, Z_DARK)
            draw_z(px, zx + 4, zy - 5, Z_BIG, Z_COLOR)
            draw_bubble(px, nx, ny, size=1)
        elif idx == 2:
            draw_z(px, zx + 1, zy - 1, Z_SMALL, Z_DARK)
            draw_z(px, zx + 5, zy - 6, Z_BIG, Z_COLOR)
            draw_bubble(px, nx, ny - 1, size=2)
        elif idx == 3:
            draw_z(px, zx + 4, zy - 7, Z_BIG, Z_COLOR)
            draw_bubble(px, nx, ny, size=1)

        frames_56.append(frame)

    for idx, f56 in enumerate(frames_56):
        to_280(f56).save(sprites_dir / f"sleep_{idx}.png", "PNG")


def main() -> None:
    pets_root = Path(__file__).resolve().parent.parent / "pets"

    # Kuro: curled black cat, back dome x=10..27, wisps at left & right
    build_frames_for_pet(
        pets_root / "kuro-neko-spirit",
        back_range=(10, 27, 24, 38),
        old_z_box=(40, 14, 48, 26),
        z_anchor=(41, 20),
        nose_anchor=(42, 42),
        wisp_boxes=[(3, 21, 9, 32), (47, 28, 53, 41)],
    )

    # Mochi: curled shiba, back dome x=9..26
    build_frames_for_pet(
        pets_root / "mochi-shiba",
        back_range=(9, 26, 26, 40),
        old_z_box=(43, 18, 49, 26),
        z_anchor=(43, 22),
        nose_anchor=(48, 41),
    )

    # Yuzu: resting capybara, back dome x=7..25
    build_frames_for_pet(
        pets_root / "yuzu-capybara",
        back_range=(7, 25, 22, 38),
        old_z_box=(43, 12, 49, 20),
        z_anchor=(43, 16),
        nose_anchor=(49, 37),
    )
    print("Refined sleep_0..sleep_3 for all 3 pets!")


if __name__ == "__main__":
    main()
