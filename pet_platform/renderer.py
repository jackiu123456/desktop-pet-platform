"""Canvas renderer supporting both PNG sprite frames and vector shapes."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path

from .models import PetDefinition, ShapeSpec

try:
    from PIL import Image, ImageOps, ImageTk

    HAS_PIL = True
except ImportError:  # pragma: no cover - optional dependency fallback
    Image = None  # type: ignore[assignment]
    ImageOps = None  # type: ignore[assignment]
    ImageTk = None  # type: ignore[assignment]
    HAS_PIL = False

def _ground_pad_px(canvas: tk.Canvas, pet: PetDefinition, target_w: int, target_h: int) -> float:
    """Measure bottom transparent padding of the pet's base idle sprite at target size."""
    if not HAS_PIL:
        return 0.0
    base_list = pet.sprites.get("idle")
    if not base_list:
        return 0.0

    pad_cache: dict[tuple[str, int, int], float] = getattr(canvas, "_ground_pad_cache", None)  # type: ignore[assignment]
    if pad_cache is None:
        pad_cache = {}
        canvas._ground_pad_cache = pad_cache  # type: ignore[attr-defined]

    base_path = base_list[0]
    key = (str(base_path), target_w, target_h)
    if key in pad_cache:
        return pad_cache[key]

    with Image.open(base_path) as raw:
        bbox = raw.convert("RGBA").getbbox()
        orig_h = raw.height
    if not bbox or orig_h <= 0:
        pad_cache[key] = 0.0
        return 0.0

    max_w = max(16, int(target_w * 0.92))
    max_h = max(16, int(target_h * 0.90))
    if (raw.width, raw.height) == (280, 280) and max(max_w, max_h) >= 56:
        rendered_h = 56 * max(1, min(max_w, max_h) // 56)
    else:
        rendered_h = min(max_h, max(16, int(round(orig_h * min(max_w / raw.width, max_h / orig_h)))))

    pad_px = ((orig_h - bbox[3]) / orig_h) * rendered_h
    pad_cache[key] = pad_px
    return pad_px


def clear_sprite_cache(canvas: tk.Canvas | None = None) -> None:
    """Clear cached PhotoImage sprites on the canvas (e.g. after reloading PNGs)."""
    if canvas is not None:
        if hasattr(canvas, "_sprite_cache"):
            canvas._sprite_cache.clear()  # type: ignore[attr-defined]
        if hasattr(canvas, "_ground_pad_cache"):
            canvas._ground_pad_cache.clear()  # type: ignore[attr-defined]


def _load_tk_sprite(
    canvas: tk.Canvas,
    sprite_path: Path,
    target_w: int,
    target_h: int,
    facing_left: bool,
) -> object | None:
    """Load, resize, mirror, and alpha-clean a PNG sprite for 1-bit overlay transparency."""
    if not HAS_PIL:
        return None

    cache: dict[tuple[str, int, int, bool], object] = getattr(canvas, "_sprite_cache", None)  # type: ignore[assignment]
    if cache is None:
        cache = {}
        canvas._sprite_cache = cache  # type: ignore[attr-defined]

    key = (str(sprite_path), target_w, target_h, facing_left)
    cached = cache.get(key)
    if cached is not None:
        return cached

    with Image.open(sprite_path) as raw:
        img = raw.convert("RGBA")

    if facing_left:
        img = ImageOps.mirror(img)

    # Fit neatly inside the target canvas with slight padding for bob/hop headroom.
    max_w = max(16, int(target_w * 0.92))
    max_h = max(16, int(target_h * 0.90))

    # Preserve crisp pixel-art blocks when sprites are exact 56x56 multiples (e.g. 280x280).
    if img.size == (280, 280) and max(max_w, max_h) >= 56:
        k = max(1, min(max_w, max_h) // 56)
        snap = 56 * k
        img = img.resize((snap, snap), Image.Resampling.NEAREST)
    else:
        img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)

    # Harden alpha cutoff so Windows -transparentcolor doesn't show dark anti-aliased halos.
    r, g, b, a = img.split()
    a = a.point(lambda p: 255 if p >= 110 else 0)
    img = Image.merge("RGBA", (r, g, b, a))

    photo = ImageTk.PhotoImage(img)
    cache[key] = photo
    return photo


def _transform_coords(
    coords: list[float],
    width: int,
    scale: float,
    facing_left: bool,
    y_offset: float,
    pair_wise_bounds: bool = False,
) -> list[float]:
    """Scale, optionally mirror horizontally, and apply vertical bob offset."""
    out: list[float] = []
    for idx in range(0, len(coords), 2):
        x = coords[idx]
        y = coords[idx + 1]
        if facing_left:
            x = width - x
        out.append(x * scale)
        out.append((y + y_offset) * scale)

    if facing_left and pair_wise_bounds and len(out) == 4:
        x0, y0, x1, y1 = out
        if x0 > x1:
            out = [x1, y0, x0, y1]
    return out


def render_frame(
    canvas: tk.Canvas,
    pet: PetDefinition,
    state: str,
    frame_index: int,
    *,
    scale: float = 1.0,
    facing_left: bool = False,
    y_offset: float = 0.0,
) -> None:
    """Clear the canvas and draw the requested PNG sprite or vector animation frame."""
    canvas.delete("pet_sprite")
    base_w, base_h = pet.canvas_size
    target_w = int(base_w * scale)
    target_h = int(base_h * scale)

    sprite_list = (
        pet.sprites.get(state)
        or (pet.sprites.get("happy") if state in ("pet", "feed") else None)
        or pet.sprites.get("idle")
    )
    if sprite_list and HAS_PIL:
        sprite_path = sprite_list[frame_index % len(sprite_list)]
        photo = _load_tk_sprite(canvas, sprite_path, target_w, target_h, facing_left)
        if photo is not None:
            cx = target_w / 2.0
            pad_px = _ground_pad_px(canvas, pet, target_w, target_h)
            bottom_y = target_h + pad_px + (y_offset * scale)
            canvas.create_image(
                cx,
                bottom_y,
                anchor=tk.S,
                image=photo,  # type: ignore[arg-type]
                tags=("pet_sprite",),
            )
            # Keep a reference on the canvas as well so Tkinter never drops the image.
            canvas._active_sprite_ref = photo  # type: ignore[attr-defined]
            return

    state_frames = (
        pet.frames.get(state)
        or (pet.frames.get("happy") if state in ("pet", "feed") else None)
        or pet.frames.get("idle")
        or []
    )
    if not state_frames:
        return
    shapes = state_frames[frame_index % len(state_frames)]
    for shape in shapes:
        _draw_shape(canvas, shape, base_w, scale, facing_left, y_offset)


def _draw_shape(
    canvas: tk.Canvas,
    shape: ShapeSpec,
    base_w: int,
    scale: float,
    facing_left: bool,
    y_offset: float,
) -> None:
    bbox_type = shape.type in ("oval", "rect", "arc")
    pts = _transform_coords(
        shape.coords,
        base_w,
        scale,
        facing_left,
        y_offset,
        pair_wise_bounds=bbox_type,
    )
    stroke_w = max(1.0, shape.width * scale) if shape.outline else 0
    tags = ("pet_sprite",)

    if shape.type == "oval":
        canvas.create_oval(
            *pts, fill=shape.fill, outline=shape.outline, width=stroke_w, tags=tags
        )
    elif shape.type == "rect":
        canvas.create_rectangle(
            *pts, fill=shape.fill, outline=shape.outline, width=stroke_w, tags=tags
        )
    elif shape.type == "polygon":
        canvas.create_polygon(
            *pts, fill=shape.fill, outline=shape.outline, width=stroke_w, tags=tags
        )
    elif shape.type == "line":
        canvas.create_line(
            *pts,
            fill=shape.fill or shape.outline or "#222222",
            width=max(1.0, shape.width * scale),
            capstyle=tk.ROUND,
            smooth=len(pts) >= 6,
            tags=tags,
        )
    elif shape.type == "arc":
        start = shape.start
        if facing_left:
            start = 180.0 - (shape.start + shape.extent)
        canvas.create_arc(
            *pts,
            start=start,
            extent=shape.extent,
            style=shape.style,
            fill=shape.fill,
            outline=shape.outline or shape.fill or "#222222",
            width=max(1.0, shape.width * scale),
            tags=tags,
        )
    elif shape.type == "text":
        canvas.create_text(
            pts[0],
            pts[1],
            text=shape.text,
            fill=shape.fill or "#222222",
            font=("Segoe UI", max(8, int(shape.font_size * scale)), "bold"),
            tags=tags,
        )
