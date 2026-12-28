"""Frameless always-on-top desktop pet overlay window."""

from __future__ import annotations

import ctypes
import json
import math
import random
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from .bubble_menu import BubbleAction, BubbleMenu, TRANSPARENT_KEY
from .i18n import normalize_language, tr
from .models import PetDefinition, discover_pets
from .renderer import clear_sprite_cache, render_frame


def get_work_area(root: tk.Misc) -> tuple[int, int, int, int]:
    """Return usable screen bounds (left, top, right, bottom) excluding the taskbar."""
    if sys.platform == "win32":
        try:
            from ctypes import wintypes

            rect = wintypes.RECT()
            ok = ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0)
            if ok and rect.right > rect.left and rect.bottom > rect.top:
                return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        except Exception:
            pass
    return (0, 0, root.winfo_screenwidth(), max(120, root.winfo_screenheight() - 48))


def clamp_position(
    x: int,
    y: int,
    win_w: int,
    win_h: int,
    work_area: tuple[int, int, int, int],
) -> tuple[int, int]:
    """Clamp window top-left (x, y) so the pet never goes below the taskbar or off-screen."""
    w_left, w_top, w_right, w_bottom = work_area
    max_x = max(w_left, w_right - win_w)
    max_y = max(w_top, w_bottom - win_h)
    return (max(w_left, min(max_x, x)), max(w_top, min(max_y, y)))


def _rounded_bubble_points(
    x0: float, y0: float, x1: float, y1: float, r: float
) -> list[float]:
    """Return polygon points for a smooth rounded rectangle."""
    r = min(r, (x1 - x0) / 3.0, (y1 - y0) / 3.0)
    return [
        x0 + r, y0,
        x1 - r, y0,
        x1, y0,
        x1, y0 + r,
        x1, y1 - r,
        x1, y1,
        x1 - r, y1,
        x0 + r, y1,
        x0, y1,
        x0, y1 - r,
        x0, y0 + r,
        x0, y0,
    ]


class DesktopPetApp:
    """Interactive desktop pet window supporting 2D roaming, anchored idle, and themed chat."""

    MOTION_TICK_MS = 33  # ~30 FPS smooth position updates
    SLEEP_PERIOD_CHOICES_MIN = (5, 10, 15)

    def __init__(
        self,
        pets_dir: Path,
        initial_pet_id: str | None = None,
        scale: float = 1.0,
        lang: str | None = None,
    ) -> None:
        self.pets_dir = pets_dir
        if getattr(sys, "frozen", False):
            self.settings_path = Path.home() / ".desktop_pet_platform" / "settings.json"
        else:
            self.settings_path = pets_dir.parent / "settings.json"
        settings = self._read_settings()
        self.lang = normalize_language(lang or settings.get("lang"))
        self.sleep_duration_min: float = self._parse_non_negative_float(
            settings.get("sleep_duration_min"), default=0.0
        )
        self.auto_sleep_min: float = self._parse_non_negative_float(
            settings.get("auto_sleep_min"), default=3.0
        )
        self.scale = max(0.6, min(2.5, scale))
        self.pets, self.load_errors = discover_pets(pets_dir)
        if not self.pets:
            raise RuntimeError(f"No valid pets found in {pets_dir}")

        self.pet_map: dict[str, PetDefinition] = {p.id: p for p in self.pets}
        if initial_pet_id and initial_pet_id in self.pet_map:
            self.current_pet = self.pet_map[initial_pet_id]
        else:
            self.current_pet = self.pets[0]

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-transparentcolor", TRANSPARENT_KEY)
        except tk.TclError:
            pass

        self.root.configure(bg=TRANSPARENT_KEY)

        self.bubble_canvas = tk.Canvas(
            self.root,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
            width=1,
            height=1,
        )
        self._bubble_visible = False

        self.canvas = tk.Canvas(
            self.root,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(side=tk.BOTTOM)

        self.state = "idle"
        self.frame_index = 0
        self.facing_left = False
        self.vx = 0.0
        self.vy = 0.0
        # Canonical anchor of the pet's feet/bottom-center on screen.
        self._pet_cx = 0.0
        self._pet_bottom_y = 0.0
        self._walk_target: tuple[float, float] | None = None
        self.happiness = 80
        self.fullness = 80
        now = time.monotonic()
        self.last_interaction = now
        self._behavior_until = now + 2.2
        self._last_idle_chat = now
        self._last_rare_idle = now
        self._first_stroll_done = False
        self._drag_offset = (0, 0)
        self._dragging = False
        self._bubble_clear_job: str | None = None
        self._anim_job: str | None = None
        self._motion_job: str | None = None
        self._behavior_job: str | None = None
        self._fx_items: list[int] = []
        self._sleep_until: float | None = None

        self.bubble_menu = BubbleMenu(self.root, lambda: get_work_area(self.root))

        self._apply_pet(self.current_pet, announce=False)
        self._place_initial_position()
        self._announce_current_pet()
        self._bind_events()

        self._schedule_next_animation(250)
        self._motion_job = self.root.after(self.MOTION_TICK_MS, self._tick_motion)
        self._behavior_job = self.root.after(2200, self._tick_behavior)

    @staticmethod
    def _parse_non_negative_float(val: object, default: float) -> float:
        try:
            num = float(val)  # type: ignore[arg-type]
            return num if num >= 0.0 else default
        except (TypeError, ValueError):
            return default

    def _read_settings(self) -> dict[str, object]:
        try:
            if self.settings_path.is_file():
                data = json.loads(self.settings_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
        except (OSError, json.JSONDecodeError):
            pass
        return {}

    def _save_settings(self) -> None:
        try:
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "lang": self.lang,
                "sleep_duration_min": self.sleep_duration_min,
                "auto_sleep_min": self.auto_sleep_min,
            }
            self.settings_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _t(self, key: str, **kwargs: object) -> str:
        return tr(self.lang, key, **kwargs)

    def _pet_name(self, pet: PetDefinition | None = None) -> str:
        target = pet or self.current_pet
        return target.localized_text(self.lang, "name")

    def _pet_quotes(self, quote_key: str) -> list[str]:
        return self.current_pet.localized_quotes(self.lang, quote_key)

    def _announce_current_pet(self) -> None:
        cat_label = self._t(f"cat_{self.current_pet.category}")
        badge = self.current_pet.chat_style.badge
        self.show_bubble(f"{badge} {self._t('greet', name=self._pet_name(), category=cat_label)}")

    def _canvas_size(self) -> tuple[int, int]:
        return (
            int(self.current_pet.canvas_size[0] * self.scale),
            int(self.current_pet.canvas_size[1] * self.scale),
        )

    def _window_size(self) -> tuple[int, int]:
        self.root.update_idletasks()
        cw, ch = self._canvas_size()
        win_w = max(cw, self.root.winfo_reqwidth())
        win_h = max(ch, self.root.winfo_reqheight())
        return (win_w, win_h)

    def _clamp_anchor(self, cx: float, bottom_y: float) -> tuple[float, float]:
        w_left, w_top, w_right, w_bottom = get_work_area(self.root)
        cw, ch = self._canvas_size()
        min_cx = w_left + cw / 2.0 + 8.0
        max_cx = max(min_cx, w_right - cw / 2.0 - 8.0)
        min_by = w_top + ch + 8.0
        max_by = max(min_by, float(w_bottom))
        return (max(min_cx, min(max_cx, cx)), max(min_by, min(max_by, bottom_y)))

    def _sync_geometry_from_anchor(self) -> None:
        """Position root window from (_pet_cx, _pet_bottom_y) so bubbles never move the pet."""
        work_area = get_work_area(self.root)
        win_w, win_h = self._window_size()
        raw_x = int(round(self._pet_cx - win_w / 2.0))
        raw_y = int(round(self._pet_bottom_y - win_h))
        cx, cy = clamp_position(raw_x, raw_y, win_w, win_h, work_area)
        self.root.geometry(f"+{cx}+{cy}")

    def _stop_motion(self, new_state: str = "idle") -> None:
        """Stop all movement and lock the pet onto its current spot."""
        self.state = new_state
        self.vx = 0.0
        self.vy = 0.0
        self._walk_target = None
        self.frame_index = 0

    def _apply_pet(self, pet: PetDefinition, announce: bool = False) -> None:
        self.current_pet = pet
        w, h = pet.canvas_size
        self.canvas.config(width=int(w * self.scale), height=int(h * self.scale))
        self.root.title(self._t("app_title", name=self._pet_name(pet)))
        self._stop_motion("idle")
        self._redraw()
        if self._pet_cx > 0.0:
            self._pet_cx, self._pet_bottom_y = self._clamp_anchor(self._pet_cx, self._pet_bottom_y)
            self._sync_geometry_from_anchor()
        if announce:
            self._announce_current_pet()

    def _place_initial_position(self) -> None:
        w_left, _, w_right, w_bottom = get_work_area(self.root)
        cw, _ = self._canvas_size()
        self._pet_cx = max(w_left + cw / 2.0 + 20.0, w_right - cw / 2.0 - 70.0)
        self._pet_bottom_y = float(w_bottom)
        self._pet_cx, self._pet_bottom_y = self._clamp_anchor(self._pet_cx, self._pet_bottom_y)
        self._sync_geometry_from_anchor()

    def _bind_events(self) -> None:
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Double-Button-1>", lambda _e: self.interact_pet())
        self.canvas.bind("<Button-3>", self._show_bubble_menu)

    def toggle_language(self) -> None:
        self.lang = "en" if self.lang == "zh-TW" else "zh-TW"
        self._save_settings()
        self.root.title(self._t("app_title", name=self._pet_name()))
        self.show_bubble(self._t("lang_switched"))

    def _show_bubble_menu(self, _event: tk.Event) -> None:
        if self.bubble_menu.is_open:
            self.bubble_menu.close()
            return

        self.root.update_idletasks()
        cw, ch = self._canvas_size()
        pet_cx = self.root.winfo_x() + self.canvas.winfo_x() + cw / 2.0
        pet_cy = self.root.winfo_y() + self.canvas.winfo_y() + ch / 2.0
        pet_radius = max(cw, ch) / 2.0

        nap_icon = "☀" if self.state == "sleep" else "☾"
        nap_label = self._t("bubble_wake") if self.state == "sleep" else self._t("bubble_nap")
        actions = [
            BubbleAction("♥", self._t("bubble_pet"), "#FFE3EC", "#FFC9DE", "#E64980", "#C2255C", self.interact_pet),
            BubbleAction("★", self._t("bubble_feed"), "#FFF3BF", "#FFE066", "#F08C00", "#D9480F", self.interact_feed),
            BubbleAction(nap_icon, nap_label, "#E7F5FF", "#D0EBFF", "#339AF0", "#1864AB", self.toggle_sleep),
            BubbleAction(
                "🐾",
                self._t("bubble_pets"),
                "#EBFBEE",
                "#D3F9D8",
                "#40C057",
                "#2B8A3E",
                self._open_pet_switcher_bubbles,
                keep_open=True,
            ),
            BubbleAction("🌐", self._t("bubble_lang"), "#E3FAFC", "#C5F6FA", "#15AABF", "#0B7285", self.toggle_language),
            BubbleAction("✕", self._t("bubble_quit"), "#FFF5F5", "#FFE3E3", "#FA5252", "#C92A2A", self.quit),
        ]
        self.bubble_menu.show(pet_cx, pet_cy, pet_radius, actions)

    def _open_pet_switcher_bubbles(self) -> None:
        items: list[BubbleAction] = []
        for pet in self.pets:
            tag = "◆" if pet.category == "anime" else "●"
            active = pet.id == self.current_pet.id
            fill = "#D0EBFF" if active else ("#F3F0FF" if pet.category == "anime" else "#FFF9DB")
            hover = "#A5D8FF" if active else ("#E5DBFF" if pet.category == "anime" else "#FFF3BF")
            outline = "#1C7ED6" if active else ("#7950F2" if pet.category == "anime" else "#E67700")
            items.append(
                BubbleAction(
                    tag,
                    self._pet_name(pet),
                    fill,
                    hover,
                    outline,
                    "#2D2A32",
                    lambda pid=pet.id: self.switch_pet(pid),
                )
            )
        items.append(
            BubbleAction(
                "↻",
                self._t("reload_pets"),
                "#F1F3F5",
                "#E9ECEF",
                "#868E96",
                "#343A40",
                self.reload_pets,
            )
        )
        self.bubble_menu.show_pet_switcher(items)

    def _on_press(self, event: tk.Event) -> None:
        if self.bubble_menu.is_open:
            self.bubble_menu.close()
        self._drag_offset = (event.x, event.y)
        self._dragging = False

    def _on_drag(self, event: tk.Event) -> None:
        self._dragging = True
        work_area = get_work_area(self.root)
        win_w, win_h = self._window_size()
        raw_x = event.x_root - self._drag_offset[0]
        raw_y = event.y_root - self._drag_offset[1]
        cx, cy = clamp_position(raw_x, raw_y, win_w, win_h, work_area)
        self._pet_cx, self._pet_bottom_y = self._clamp_anchor(
            cx + win_w / 2.0, float(cy + win_h)
        )
        self.root.geometry(f"+{cx}+{cy}")
        if self.state != "sleep":
            ground_by = float(work_area[3])
            if self._pet_bottom_y < ground_by - 8.0 and "fall" in self.current_pet.sprites:
                if self.state != "fall":
                    self._stop_motion("fall")
                    self._redraw()
                    self._reschedule_animation(self._current_anim_delay())

    def _on_release(self, _event: tk.Event) -> None:
        was_dragging = self._dragging
        self._dragging = False
        self._pet_cx, self._pet_bottom_y = self._clamp_anchor(self._pet_cx, self._pet_bottom_y)
        self._sync_geometry_from_anchor()
        ground_by = float(get_work_area(self.root)[3])
        if not was_dragging:
            if self.state == "sleep":
                self.wake_up()
            else:
                self.last_interaction = time.monotonic()
                self._stop_motion("happy")
                self._behavior_until = time.monotonic() + 2.2
                self.show_bubble(random.choice(self._pet_quotes("click")))
                self._redraw()
                self._reschedule_animation(self._current_anim_delay())
        elif self.state != "sleep":
            self.last_interaction = time.monotonic()
            if self._pet_bottom_y < ground_by - 4.0:
                self._stop_motion("fall")
                self.vy = 2.5
                self._behavior_until = time.monotonic() + 3.5
                self._redraw()
                self._reschedule_animation(self._current_anim_delay())
            else:
                self._stop_motion("idle")
                self._behavior_until = time.monotonic() + 3.5
                self._redraw()
                self._reschedule_animation(self._current_anim_delay())

    def interact_pet(self) -> None:
        self.last_interaction = time.monotonic()
        self._sleep_until = None
        self.happiness = min(100, self.happiness + 12)
        next_state = "pet" if "pet" in self.current_pet.sprites else "happy"
        self._stop_motion(next_state)
        self._behavior_until = time.monotonic() + 2.6
        self.show_bubble(random.choice(self._pet_quotes("pet")))
        self._spawn_fx("♥", "#FF5C8A")
        self._redraw()
        self._reschedule_animation(self._current_anim_delay())

    def interact_feed(self) -> None:
        self.last_interaction = time.monotonic()
        self._sleep_until = None
        self.fullness = min(100, self.fullness + 18)
        self.happiness = min(100, self.happiness + 6)
        next_state = "feed" if "feed" in self.current_pet.sprites else "happy"
        self._stop_motion(next_state)
        self._behavior_until = time.monotonic() + 2.8
        self.show_bubble(random.choice(self._pet_quotes("feed")))
        self._spawn_fx("★", "#FFB703")
        self._redraw()
        self._reschedule_animation(self._current_anim_delay())

    def start_sleep(self) -> None:
        """Put the pet to sleep for a configured or random 5/10/15-min period (click to wake early)."""
        self._stop_motion("sleep")
        if self.sleep_duration_min > 0.0:
            duration_min = self.sleep_duration_min
        else:
            duration_min = float(random.choice(self.SLEEP_PERIOD_CHOICES_MIN))
        self._sleep_until = time.monotonic() + duration_min * 60.0
        self.show_bubble(random.choice(self._pet_quotes("sleep")))
        self._redraw()
        self._reschedule_animation(self._current_anim_delay())

    def wake_up(self) -> None:
        """Wake the sleeping pet when clicked or timer expires."""
        self._sleep_until = None
        self.last_interaction = time.monotonic()
        self._stop_motion("idle")
        self._behavior_until = time.monotonic() + 3.0
        self.show_bubble(random.choice(self._pet_quotes("click")))
        self._redraw()
        self._reschedule_animation(self._current_anim_delay())

    def toggle_sleep(self) -> None:
        if self.state == "sleep":
            self.wake_up()
        else:
            self.start_sleep()

    def switch_pet(self, pet_id: str) -> None:
        if pet_id in self.pet_map:
            self._apply_pet(self.pet_map[pet_id], announce=True)
            self._behavior_until = time.monotonic() + 2.2
            self._reschedule_animation(self._current_anim_delay())

    def reload_pets(self) -> None:
        clear_sprite_cache(self.canvas)
        pets, errors = discover_pets(self.pets_dir)
        if pets:
            self.pets = pets
            self.pet_map = {p.id: p for p in pets}
            if self.current_pet.id in self.pet_map:
                self._apply_pet(self.pet_map[self.current_pet.id])
            self.show_bubble(self._t("loaded_pets", count=len(pets)))
        if errors:
            details = "\n".join(f"- {p.name}: {err}" for p, err in errors)
            messagebox.showwarning(self._t("warnings_title"), details)

    def _draw_styled_chatbox(self, text: str) -> None:
        """Render a character-themed rounded speech bubble on bubble_canvas."""
        style = self.current_pet.chat_style
        bc = self.bubble_canvas
        bc.delete("all")

        font = ("Microsoft JhengHei UI", 9, "bold")
        pad_x = 12
        pad_y = 8
        tail_h = 8
        max_text_w = 196

        tmp_id = bc.create_text(
            0,
            0,
            text=text,
            font=font,
            width=max_text_w,
            anchor=tk.NW,
        )
        x0, y0, x1, y1 = bc.bbox(tmp_id)
        bc.delete(tmp_id)

        tw = max(48, x1 - x0)
        th = max(18, y1 - y0)
        box_w = int(tw + pad_x * 2)
        box_h = int(th + pad_y * 2)
        total_w = max(box_w + 4, 80)
        total_h = box_h + tail_h + 2

        bc.config(width=total_w, height=total_h)
        bx0 = 2
        by0 = 2
        bx1 = total_w - 2
        by1 = box_h

        pts = _rounded_bubble_points(bx0, by0, bx1, by1, 12.0)
        bc.create_polygon(
            *pts,
            smooth=True,
            fill=style.bg,
            outline=style.border,
            width=2,
        )
        bc.create_line(
            bx0 + 12,
            by0 + 3,
            bx1 - 12,
            by0 + 3,
            fill=style.accent,
            width=2,
            capstyle=tk.ROUND,
        )
        mid_x = total_w / 2.0
        bc.create_polygon(
            mid_x - 7,
            by1 - 1,
            mid_x + 7,
            by1 - 1,
            mid_x,
            by1 + tail_h,
            fill=style.bg,
            outline=style.border,
            width=2,
        )
        bc.create_line(
            mid_x - 6,
            by1,
            mid_x + 6,
            by1,
            fill=style.bg,
            width=3,
        )
        bc.create_text(
            total_w / 2.0,
            by0 + (by1 - by0) / 2.0 + 1,
            text=text,
            fill=style.fg,
            font=font,
            width=max_text_w,
            justify=tk.CENTER,
        )

    def show_bubble(self, text: str, duration_ms: int = 3800) -> None:
        self._draw_styled_chatbox(text)
        if not self._bubble_visible:
            self.bubble_canvas.pack(side=tk.TOP, pady=(0, 2))
            self._bubble_visible = True
        self._sync_geometry_from_anchor()

        if self._bubble_clear_job:
            self.root.after_cancel(self._bubble_clear_job)
        self._bubble_clear_job = self.root.after(duration_ms, self._hide_bubble)

    def _hide_bubble(self) -> None:
        if self._bubble_visible:
            self.bubble_canvas.pack_forget()
            self._bubble_visible = False
        self._sync_geometry_from_anchor()
        self._bubble_clear_job = None

    def _spawn_fx(self, symbol: str, color: str) -> None:
        w = int(self.current_pet.canvas_size[0] * self.scale)
        item = self.canvas.create_text(
            w * 0.5 + random.randint(-14, 14),
            18,
            text=symbol,
            fill=color,
            font=("Segoe UI", int(14 * self.scale), "bold"),
        )
        self._fx_items.append(item)
        self.root.after(700, lambda i=item: self._remove_fx(i))

    def _remove_fx(self, item: int) -> None:
        self.canvas.delete(item)
        if item in self._fx_items:
            self._fx_items.remove(item)

    def _redraw(self) -> None:
        bob = 0.0
        has_idle_sprites = len(self.current_pet.sprites.get("idle", [])) > 1
        if self.state == "idle" and not has_idle_sprites:
            bob = self.current_pet.behavior.idle_bob * (1 if self.frame_index % 2 else -1) * 0.5
        elif self.state == "happy":
            bob = -self.current_pet.behavior.hop_height if self.frame_index % 2 else 0.0
        render_frame(
            self.canvas,
            self.current_pet,
            self.state,
            self.frame_index,
            scale=self.scale,
            facing_left=self.facing_left,
            y_offset=bob,
        )

    def _current_anim_delay(self) -> int:
        behavior = self.current_pet.behavior
        if self.state == "idle":
            idle_frames = self.current_pet.sprites.get("idle") or self.current_pet.frames.get("idle") or []
            base_idle = max(1600, behavior.idle_interval_ms)
            if self.frame_index == 0:
                return int(base_idle * 1.45)  # Calm resting pose (~4s)
            if self.frame_index == 1:
                return 1100  # Gentle blink/smile
            if len(idle_frames) >= 6:
                # Smooth 4-frame screen interaction: ready -> leap -> hold press -> land
                if self.frame_index == 4:
                    return 750
                return 140
            if self.frame_index >= 2:
                return 1400
            return 1100
        if self.state == "sleep":
            return max(900, behavior.idle_interval_ms)
        if self.state == "fall":
            return 160
        if self.state == "land":
            return 150 if self.frame_index == 0 else 170
        if self.state in ("pet", "feed"):
            return 260
        return max(80, behavior.frame_interval_ms)

    def _advance_idle_frame(self) -> None:
        idle_frames = self.current_pet.sprites.get("idle") or self.current_pet.frames.get("idle") or []
        count = len(idle_frames)
        if count <= 1:
            self.frame_index = 0
            return

        # Continue a multi-frame idle sequence (idle_2 -> idle_3 -> ... -> last -> 0).
        if self.frame_index >= 2:
            if self.frame_index + 1 < count:
                self.frame_index += 1
            else:
                self.frame_index = 0
            return

        if self.frame_index == 1:
            self.frame_index = 0
            return

        now = time.monotonic()
        if count >= 3 and (now - self._last_rare_idle) >= 16.0 and random.random() < 0.35:
            self.frame_index = 2
            self._last_rare_idle = now
        else:
            self.frame_index = 1

    def _schedule_next_animation(self, delay_ms: int) -> None:
        self._anim_job = self.root.after(delay_ms, self._tick_animation)

    def _reschedule_animation(self, delay_ms: int) -> None:
        if self._anim_job is not None:
            self.root.after_cancel(self._anim_job)
            self._anim_job = None
        self._schedule_next_animation(delay_ms)

    def _tick_animation(self) -> None:
        if self.state == "idle":
            self._advance_idle_frame()
        elif self.state == "land":
            land_frames = self.current_pet.sprites.get("land") or []
            if self.frame_index + 1 < len(land_frames):
                self.frame_index += 1
            else:
                self._stop_motion("idle")
                self._behavior_until = time.monotonic() + 3.0
        else:
            self.frame_index += 1
        self._redraw()
        self._schedule_next_animation(self._current_anim_delay())

    def _tick_motion(self) -> None:
        """Smooth ~30 FPS taskbar walking & gravity fall/land; stays still when stopped."""
        w_left, _, w_right, w_bottom = get_work_area(self.root)
        cw, _ = self._canvas_size()
        min_cx = w_left + cw / 2.0 + 12.0
        max_cx = max(min_cx, w_right - cw / 2.0 - 12.0)
        ground_by = float(w_bottom)

        if not self._dragging:
            moved = False
            # Float/fall gently back down onto the black taskbar when released above it.
            if self._pet_bottom_y < ground_by:
                if self.state == "fall":
                    self.vy = min(13.0, max(2.5, self.vy + 0.65))
                    step = self.vy
                else:
                    step = 7.0
                self._pet_bottom_y = min(ground_by, self._pet_bottom_y + step)
                moved = True
                if self._pet_bottom_y >= ground_by and self.state == "fall":
                    if "land" in self.current_pet.sprites:
                        self._stop_motion("land")
                    else:
                        self._stop_motion("idle")
                    self._behavior_until = time.monotonic() + 3.0
                    self._redraw()
                    self._reschedule_animation(self._current_anim_delay())

            if self.state == "walk" and self.vx != 0.0:
                next_cx = self._pet_cx + self.vx
                if next_cx <= min_cx:
                    next_cx = min_cx
                    self.vx = abs(self.vx)
                    self.facing_left = False
                elif next_cx >= max_cx:
                    next_cx = max_cx
                    self.vx = -abs(self.vx)
                    self.facing_left = True
                self._pet_cx = next_cx
                moved = True

                if self._walk_target is not None:
                    tx, _ = self._walk_target
                    if abs(tx - self._pet_cx) <= max(8.0, abs(self.vx) + 2.0):
                        self._stop_motion("idle")
                        self._behavior_until = time.monotonic() + random.uniform(4.5, 9.0)
                        self._redraw()
                        self._reschedule_animation(self._current_anim_delay())

            if moved:
                self._sync_geometry_from_anchor()

        self._motion_job = self.root.after(self.MOTION_TICK_MS, self._tick_motion)

    def _start_walk(self) -> None:
        w_left, _, w_right, w_bottom = get_work_area(self.root)
        cw, _ = self._canvas_size()
        min_cx = w_left + cw / 2.0 + 24.0
        max_cx = max(min_cx, w_right - cw / 2.0 - 24.0)

        tx = random.uniform(min_cx, max_cx)
        for _ in range(6):
            if abs(tx - self._pet_cx) >= 180.0:
                break
            tx = random.uniform(min_cx, max_cx)

        dx = tx - self._pet_cx
        direction = 1.0 if dx >= 0 else -1.0
        speed = max(1.8, self.current_pet.behavior.walk_speed)

        self.state = "walk"
        self.frame_index = 0
        self.vx = direction * speed
        self.vy = 0.0
        self.facing_left = self.vx < 0
        self._walk_target = (tx, float(w_bottom))
        self._behavior_until = time.monotonic() + min(7.5, max(3.0, abs(dx) / (speed * 28.0) + 1.0))
        self._redraw()
        self._reschedule_animation(self._current_anim_delay())

    def _tick_behavior(self) -> None:
        now = time.monotonic()

        if self.state == "sleep":
            if self._sleep_until is not None and now >= self._sleep_until:
                self.wake_up()
        elif self.state in ("fall", "land"):
            pass
        elif self.auto_sleep_min > 0.0 and (now - self.last_interaction) >= self.auto_sleep_min * 60.0:
            self.start_sleep()
        elif now >= self._behavior_until:
            if not self._first_stroll_done:
                self._first_stroll_done = True
                self._start_walk()
            elif self.state in ("happy", "pet", "feed", "walk"):
                self._stop_motion("idle")
                self._behavior_until = now + random.uniform(4.5, 9.0)
                self._redraw()
                self._reschedule_animation(self._current_anim_delay())
            else:
                if random.random() < self.current_pet.behavior.move_chance:
                    self._start_walk()
                else:
                    self._behavior_until = now + random.uniform(4.5, 8.5)
                    if now - self._last_idle_chat >= 18.0:
                        self._last_idle_chat = now
                        self.show_bubble(random.choice(self._pet_quotes("idle")))

        self._behavior_job = self.root.after(800, self._tick_behavior)

    def quit(self) -> None:
        """Cancel pending scheduled callbacks and close the desktop pet cleanly."""
        self.bubble_menu.close()
        for job in (self._bubble_clear_job, self._anim_job, self._motion_job, self._behavior_job):
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except tk.TclError:
                    pass
        self._bubble_clear_job = None
        self._anim_job = None
        self._motion_job = None
        self._behavior_job = None
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> None:
        self.root.mainloop()
