"""Clean, well-spaced floating bubble grid menu for right-click pet actions."""

from __future__ import annotations

import math
import tkinter as tk
from dataclasses import dataclass
from typing import Callable

TRANSPARENT_KEY = "#010203"


@dataclass(frozen=True)
class BubbleAction:
    """Single clickable bubble item in the floating context menu."""

    icon: str
    label: str
    fill: str
    hover_fill: str
    outline: str
    text_color: str
    callback: Callable[[], None]
    keep_open: bool = False


def compute_bubble_positions(
    count: int,
    center_x: float,
    center_y: float,
    radius_x: float,
    radius_y: float,
    bubble_w: int,
    bubble_h: int,
    work_area: tuple[int, int, int, int],
) -> list[tuple[float, float]]:
    """Compute tidy, non-overlapping 4-column grid positions inside work_area."""
    if count <= 0:
        return []

    w_left, w_top, w_right, w_bottom = work_area
    cols = 3 if count in (5, 6) else min(4, count)
    rows = math.ceil(count / cols)
    col_step = max(float(bubble_w) + 28.0, 74.0)
    row_step = max(float(bubble_h) + 28.0, 74.0)

    grid_w = (cols - 1) * col_step + bubble_w
    grid_h = (rows - 1) * row_step + bubble_h
    pad = 12.0

    # Prefer hovering cleanly above the pet; flip below if too close to the top edge.
    origin_x = center_x - grid_w / 2.0
    origin_y = center_y - max(70.0, radius_y) - grid_h - 10.0
    if origin_y < w_top + pad:
        origin_y = center_y + max(70.0, radius_y) + 10.0

    origin_x = max(w_left + pad, min(w_right - pad - grid_w, origin_x))
    origin_y = max(w_top + pad, min(w_bottom - pad - grid_h, origin_y))

    positions: list[tuple[float, float]] = []
    for idx in range(count):
        r = idx // cols
        c = idx % cols
        bx = origin_x + bubble_w / 2.0 + c * col_step
        by = origin_y + bubble_h / 2.0 + r * row_step
        positions.append((bx, by))
    return positions


class BubbleMenu:
    """Borderless floating 2-row circular bubble cluster with crisp captions."""

    BUBBLE_SIZE = 42

    def __init__(
        self,
        parent: tk.Tk,
        work_area_provider: Callable[[], tuple[int, int, int, int]],
    ) -> None:
        self.parent = parent
        self.work_area_provider = work_area_provider
        self.window: tk.Toplevel | None = None
        self.sub_window: tk.Toplevel | None = None
        self._item_actions: dict[int, BubbleAction] = {}
        self._circle_centers: dict[int, tuple[float, float]] = {}
        self._pet_cx = 0.0
        self._pet_cy = 0.0
        self._win_x = 0
        self._win_y = 0
        self._win_w = 0
        self._win_h = 0

    @property
    def is_open(self) -> bool:
        return self.window is not None and self.window.winfo_exists()

    def close(self) -> None:
        self.close_sub_menu()
        if self.window is not None:
            try:
                self.window.destroy()
            except tk.TclError:
                pass
            self.window = None
        self._item_actions.clear()
        self._circle_centers.clear()

    def close_sub_menu(self) -> None:
        if self.sub_window is not None:
            try:
                self.sub_window.destroy()
            except tk.TclError:
                pass
            self.sub_window = None

    def show(
        self,
        pet_cx: float,
        pet_cy: float,
        pet_radius: float,
        actions: list[BubbleAction],
    ) -> None:
        """Open the tidy 4-column circular bubble cluster above/near the pet."""
        self.close()
        self._pet_cx = pet_cx
        self._pet_cy = pet_cy

        work_area = self.work_area_provider()
        w_left, w_top, w_right, w_bottom = work_area

        d = self.BUBBLE_SIZE
        centers = compute_bubble_positions(
            len(actions),
            pet_cx,
            pet_cy,
            pet_radius,
            pet_radius,
            d,
            d + 16,  # Include caption badge headroom
            work_area,
        )
        if not centers:
            return

        half = d / 2.0
        min_x = max(w_left, int(min(cx - half - 18 for cx, _ in centers)))
        min_y = max(w_top, int(min(cy - half - 8 for _, cy in centers)))
        max_x = min(w_right, int(max(cx + half + 18 for cx, _ in centers)))
        max_y = min(w_bottom, int(max(cy + half + 24 for _, cy in centers)))

        win_w = max(d + 36, max_x - min_x)
        win_h = max(d + 36, max_y - min_y)
        self._win_x = min_x
        self._win_y = min_y
        self._win_w = win_w
        self._win_h = win_h

        win = tk.Toplevel(self.parent)
        win.title("Desktop Pet Menu")
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        try:
            win.attributes("-transparentcolor", TRANSPARENT_KEY)
        except tk.TclError:
            pass
        win.configure(bg=TRANSPARENT_KEY)
        win.geometry(f"{win_w}x{win_h}+{min_x}+{min_y}")

        canvas = tk.Canvas(
            win,
            width=win_w,
            height=win_h,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
        )
        canvas.pack(fill=tk.BOTH, expand=True)

        for (cx, cy), action in zip(centers, actions):
            lx = cx - min_x
            ly = cy - min_y
            self._draw_circle_bubble(canvas, lx, ly, cx, cy, d, action)

        canvas.bind("<Button-1>", self._on_canvas_click)
        canvas.bind("<Button-3>", lambda _e: self.close())
        win.bind("<Escape>", lambda _e: self.close())
        win.bind("<FocusOut>", self._on_focus_out)

        self.window = win
        win.focus_force()

    def show_pet_switcher(self, items: list[BubbleAction]) -> None:
        """Open a clean floating stack of pet pills beside the main bubble cluster."""
        if self.sub_window is not None and self.sub_window.winfo_exists():
            self.close_sub_menu()
            return

        if not items:
            return

        work_area = self.work_area_provider()
        w_left, w_top, w_right, w_bottom = work_area

        pill_w = 152
        pill_h = 32
        gap = 10
        pad = 8
        win_w = pill_w + pad * 2
        win_h = len(items) * pill_h + max(0, len(items) - 1) * gap + pad * 2

        # Place cleanly to the left or right of the main bubble cluster without overlap.
        left_x = self._win_x - win_w - 8
        right_x = self._win_x + self._win_w + 8
        if left_x >= w_left + 8:
            x = left_x
        elif right_x + win_w <= w_right - 8:
            x = right_x
        else:
            x = max(w_left + 8, min(w_right - win_w - 8, int(self._pet_cx - win_w / 2)))

        y = int(self._win_y + (self._win_h - win_h) / 2.0)
        y = max(w_top + 8, min(w_bottom - win_h - 8, y))

        sub = tk.Toplevel(self.parent)
        sub.title("Desktop Pet Switcher")
        sub.overrideredirect(True)
        sub.attributes("-topmost", True)
        try:
            sub.attributes("-transparentcolor", TRANSPARENT_KEY)
        except tk.TclError:
            pass
        sub.configure(bg=TRANSPARENT_KEY)
        sub.geometry(f"{win_w}x{win_h}+{x}+{y}")

        canvas = tk.Canvas(
            sub,
            width=win_w,
            height=win_h,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
        )
        canvas.pack(fill=tk.BOTH, expand=True)

        for idx, action in enumerate(items):
            cx = win_w / 2
            cy = pad + pill_h / 2 + idx * (pill_h + gap)
            self._draw_pill_bubble(canvas, cx, cy, pill_w, pill_h, action)

        canvas.bind("<Button-1>", self._on_sub_click)
        canvas.bind("<Button-3>", lambda _e: self.close())
        sub.bind("<Escape>", lambda _e: self.close())
        self.sub_window = sub

    def _draw_circle_bubble(
        self,
        canvas: tk.Canvas,
        lx: float,
        ly: float,
        screen_cx: float,
        screen_cy: float,
        diameter: int,
        action: BubbleAction,
    ) -> None:
        r = diameter / 2.0
        tag = f"circle_{len(self._item_actions)}"
        bg_id = canvas.create_oval(
            lx - r,
            ly - r,
            lx + r,
            ly + r,
            fill=action.fill,
            outline=action.outline,
            width=2,
            tags=(tag, "bubble"),
        )
        # Subtle glossy bubble highlight dot at top-left.
        canvas.create_oval(
            lx - r * 0.55,
            ly - r * 0.58,
            lx - r * 0.25,
            ly - r * 0.28,
            fill="#FFFFFF",
            outline="",
            tags=(tag, "bubble"),
        )
        icon_id = canvas.create_text(
            lx,
            ly,
            text=action.icon,
            fill=action.text_color,
            font=("Segoe UI", 14, "bold"),
            tags=(tag, "bubble"),
        )

        # Compact caption pill right underneath the circle so every icon is clear at a glance.
        cap_w = max(44, min(64, len(action.label) * 11 + 14))
        cap_y = ly + r + 8
        cap_pts = _pill_polygon_points(lx - cap_w / 2.0, cap_y - 8, lx + cap_w / 2.0, cap_y + 8, 8.0)
        cap_bg = canvas.create_polygon(
            *cap_pts,
            smooth=True,
            fill="#FFFDF9",
            outline=action.outline,
            width=1.5,
            tags=(tag, "bubble"),
        )
        cap_txt = canvas.create_text(
            lx,
            cap_y,
            text=action.label,
            fill=action.text_color,
            font=("Microsoft JhengHei UI", 8, "bold"),
            tags=(tag, "bubble"),
        )

        for item_id in (bg_id, icon_id, cap_bg, cap_txt):
            self._item_actions[item_id] = action
        self._circle_centers[bg_id] = (screen_cx, screen_cy)

        canvas.tag_bind(
            tag,
            "<Enter>",
            lambda _e, c=canvas, bid=bg_id, act=action: self._on_hover(c, bid, act, True),
        )
        canvas.tag_bind(
            tag,
            "<Leave>",
            lambda _e, c=canvas, bid=bg_id, act=action: self._on_hover(c, bid, act, False),
        )

    def _draw_pill_bubble(
        self,
        canvas: tk.Canvas,
        cx: float,
        cy: float,
        width: int,
        height: int,
        action: BubbleAction,
    ) -> None:
        r = height / 2.0
        pts = _pill_polygon_points(cx - width / 2.0, cy - r, cx + width / 2.0, cy + r, r)
        tag = f"pill_{len(self._item_actions)}"
        bg_id = canvas.create_polygon(
            *pts,
            smooth=True,
            fill=action.fill,
            outline=action.outline,
            width=2,
            tags=(tag, "bubble"),
        )
        txt_id = canvas.create_text(
            cx,
            cy,
            text=f"{action.icon} {action.label}",
            fill=action.text_color,
            font=("Microsoft JhengHei UI", 9, "bold"),
            tags=(tag, "bubble"),
        )
        self._item_actions[bg_id] = action
        self._item_actions[txt_id] = action

        canvas.tag_bind(
            tag,
            "<Enter>",
            lambda _e, c=canvas, bid=bg_id, act=action: self._on_hover(c, bid, act, True),
        )
        canvas.tag_bind(
            tag,
            "<Leave>",
            lambda _e, c=canvas, bid=bg_id, act=action: self._on_hover(c, bid, act, False),
        )

    def _on_hover(
        self,
        canvas: tk.Canvas,
        bg_id: int,
        action: BubbleAction,
        entering: bool,
    ) -> None:
        try:
            canvas.itemconfigure(bg_id, fill=action.hover_fill if entering else action.fill)
            canvas.configure(cursor="hand2" if entering else "")
        except tk.TclError:
            pass

    def _on_canvas_click(self, event: tk.Event) -> None:
        canvas: tk.Canvas = event.widget
        hits = canvas.find_overlapping(event.x - 1, event.y - 1, event.x + 1, event.y + 1)
        for item_id in reversed(hits):
            action = self._item_actions.get(item_id)
            if action is not None:
                if not action.keep_open:
                    self.close()
                action.callback()
                return
        self.close()

    def _on_sub_click(self, event: tk.Event) -> None:
        canvas: tk.Canvas = event.widget
        hits = canvas.find_overlapping(event.x - 1, event.y - 1, event.x + 1, event.y + 1)
        for item_id in reversed(hits):
            action = self._item_actions.get(item_id)
            if action is not None:
                self.close()
                action.callback()
                return
        self.close_sub_menu()

    def _on_focus_out(self, _event: tk.Event) -> None:
        self.parent.after(80, self._check_focus)

    def _check_focus(self) -> None:
        if not self.is_open:
            return
        focused = self.parent.focus_get()
        if focused is None:
            self.close()
            return
        top = focused.winfo_toplevel()
        if top is not self.window and top is not self.sub_window:
            self.close()


def _pill_polygon_points(
    x0: float, y0: float, x1: float, y1: float, r: float
) -> list[float]:
    """Generate control points for a smooth rounded-pill polygon."""
    mid_y = (y0 + y1) / 2.0
    inset = min(r * 0.85, (x1 - x0) / 3.0)
    return [
        x0 + inset, y0,
        x1 - inset, y0,
        x1, y0,
        x1, mid_y,
        x1, y1,
        x1 - inset, y1,
        x0 + inset, y1,
        x0, y1,
        x0, mid_y,
        x0, y0,
    ]
