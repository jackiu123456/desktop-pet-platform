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
from .i18n import get_pair_greeting, normalize_language, tr
from .models import PetDefinition, discover_pets
from .renderer import HAS_PIL, clear_sprite_cache, render_frame
from .shortcut import create_desktop_shortcut

if HAS_PIL:
    from PIL import Image, ImageTk

FEED_FX_MAP: dict[str, str] = {
    "kuro-neko-spirit": "taiyaki",
    "mochi-shiba": "bone",
    "yuzu-capybara": "yuzu",
}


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


def _pill_bubble_points(
    x0: float, y0: float, x1: float, y1: float, radius: float = 20.0, steps: int = 8
) -> list[float]:
    """Return dense polygon vertices for a smooth capsule/cloud-pill frame."""
    r = max(4.0, min(radius, (x1 - x0) / 2.2, (y1 - y0) / 2.0))
    pts: list[float] = []
    corners = (
        (x1 - r, y0 + r, -math.pi / 2.0, 0.0),
        (x1 - r, y1 - r, 0.0, math.pi / 2.0),
        (x0 + r, y1 - r, math.pi / 2.0, math.pi),
        (x0 + r, y0 + r, math.pi, 1.5 * math.pi),
    )
    for cx, cy, start_a, end_a in corners:
        for idx in range(steps + 1):
            a = start_a + (end_a - start_a) * (idx / steps)
            pts.extend((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


class DesktopPetApp:
    """Interactive desktop pet window supporting 2D roaming, anchored idle, and themed chat."""

    MOTION_TICK_MS = 8  # ~120 FPS smooth position & trajectory updates
    FX_TICK_MS = 8  # ~120 FPS floating particle glide
    SLEEP_PERIOD_CHOICES_MIN = (5, 10, 15)
    RARE_IDLE_DELAYS: dict[str, dict[int, int]] = {
        # Kuro: 8-frame parabolic backflip (crouch -> aerial flip -> land squash & sit)
        "kuro-neko-spirit": {2: 125, 3: 95, 4: 90, 5: 115, 6: 90, 7: 85, 8: 135, 9: 210},
        # Mochi: 8-frame belly-up rollover (bow -> side -> belly wiggle -> spring wag & sit)
        "mochi-shiba": {2: 135, 3: 115, 4: 145, 5: 220, 6: 125, 7: 130, 8: 160, 9: 220},
        # Yuzu: 8-frame citrus toss & nose boop (tilt -> pop -> nose balance -> catch on head)
        "yuzu-capybara": {2: 140, 3: 115, 4: 120, 5: 150, 6: 140, 7: 240, 8: 150, 9: 220},
    }

    def __init__(
        self,
        pets_dir: Path,
        initial_pet_id: str | None = None,
        scale: float = 1.0,
        lang: str | None = None,
        *,
        master_app: DesktopPetApp | None = None,
        load_companions: bool = False,
        all_pets: bool = False,
        remember_pet: bool = False,
        settings_path: Path | None = None,
        spawn_offset_ratio: float | None = None,
    ) -> None:
        self.master_app = master_app
        self.pets_dir = pets_dir
        self._load_companions_enabled = load_companions and master_app is None
        self._remember_pet_enabled = remember_pet and master_app is None
        self._spawn_offset_ratio = spawn_offset_ratio
        self.companions: list[DesktopPetApp] = []
        self._pair_cooldowns: dict[tuple[str, str], float] = {}
        self._last_social_ts = 0.0
        self._fx_photo_cache: dict[tuple[str, float], object] = {}
        self._fx_refs: dict[int, object] = {}

        if master_app is not None:
            self.settings_path = master_app.settings_path
            self.lang = master_app.lang
            self.sleep_duration_min = master_app.sleep_duration_min
            self.auto_sleep_min = master_app.auto_sleep_min
            self.scale = master_app.scale
            self.pets = master_app.pets
            self.load_errors = master_app.load_errors
            self.pet_map = master_app.pet_map
            self.root: tk.Tk | tk.Toplevel = tk.Toplevel(master_app.root)
        else:
            if settings_path is not None:
                self.settings_path = settings_path
            elif getattr(sys, "frozen", False):
                self.settings_path = Path.home() / ".desktop_pet_platform" / "settings.json"
            else:
                self.settings_path = pets_dir.parent / "settings.json"
            settings = self._read_settings()
            self.lang = normalize_language(lang or settings.get("lang"))
            self._desktop_shortcut_created = bool(settings.get("desktop_shortcut_created", False))
            self.sleep_duration_min = self._parse_non_negative_float(
                settings.get("sleep_duration_min"), default=0.0
            )
            self.auto_sleep_min = self._parse_non_negative_float(
                settings.get("auto_sleep_min"), default=3.0
            )
            self.scale = max(0.6, min(2.5, scale))
            self.pets, self.load_errors = discover_pets(pets_dir)
            if not self.pets:
                raise RuntimeError(f"No valid pets found in {pets_dir}")
            self.pet_map: dict[str, PetDefinition] = {p.id: p for p in self.pets}
            self.root = tk.Tk()

        saved_pet_id = settings.get("last_pet") if master_app is None else None
        if initial_pet_id and initial_pet_id in self.pet_map:
            self.current_pet = self.pet_map[initial_pet_id]
        elif (
            self._remember_pet_enabled
            and isinstance(saved_pet_id, str)
            and saved_pet_id in self.pet_map
        ):
            self.current_pet = self.pet_map[saved_pet_id]
        else:
            self.current_pet = self.pets[0]
        if master_app is None:
            self._last_picked_pet_id: str | None = (
                self.current_pet.id if (self._remember_pet_enabled or isinstance(saved_pet_id, str)) else None
            )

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
        self._behavior_until = now + 4.5
        self._last_idle_chat = now
        self._last_rare_idle = now
        self._rare_idle_count = 0
        self._first_stroll_done = False
        self._backflip_start_ts: float | None = None
        self._backflip_origin_cx = 0.0
        self._backflip_target_cx = 0.0
        self._backflip_ground_y = 0.0
        self._drag_offset = (0, 0)
        self._dragging = False
        self._bubble_clear_job: str | None = None
        self._anim_job: str | None = None
        self._motion_job: str | None = None
        self._behavior_job: str | None = None
        self._fx_items: list[int] = []
        self._sleep_until: float | None = None
        self._last_motion_ts = now
        self._cached_work_area: tuple[int, int, int, int] | None = None
        self._work_area_ts = 0.0
        self._last_geom_pos: tuple[int, int] | None = None

        self.bubble_menu = BubbleMenu(self.root, lambda: get_work_area(self.root))

        self._apply_pet(self.current_pet, announce=False)
        self._place_initial_position()
        self._announce_current_pet()
        self._bind_events()

        if (
            master_app is None
            and self._remember_pet_enabled
            and getattr(sys, "frozen", False)
            and sys.platform == "win32"
            and not self._desktop_shortcut_created
        ):
            self.create_desktop_icon(announce=False)

        self._schedule_next_animation(250)
        self._motion_job = self.root.after(self.MOTION_TICK_MS, self._tick_motion)
        self._behavior_job = self.root.after(2200, self._tick_behavior)

        if master_app is None:
            if all_pets:
                self.summon_all_pets(announce=False, save=False)
            elif self._load_companions_enabled:
                saved_companions = settings.get("companions")
                if isinstance(saved_companions, list):
                    slots = len(saved_companions)
                    for idx, pid in enumerate(saved_companions):
                        if isinstance(pid, str):
                            ratio = 0.22 + 0.45 * (idx / max(1, slots - 1)) if slots > 1 else 0.30
                            self.summon_companion(pid, save=False, offset_ratio=ratio)

    def _hub(self) -> DesktopPetApp:
        return self.master_app if self.master_app is not None else self

    def all_pet_windows(self) -> list[DesktopPetApp]:
        hub = self._hub()
        return [hub, *[c for c in hub.companions if c.root.winfo_exists()]]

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
        hub = self._hub()
        try:
            hub.settings_path.parent.mkdir(parents=True, exist_ok=True)
            existing = hub._read_settings()
            payload: dict[str, object] = {
                "lang": hub.lang,
                "sleep_duration_min": hub.sleep_duration_min,
                "auto_sleep_min": hub.auto_sleep_min,
            }
            if hub._remember_pet_enabled:
                payload["last_pet"] = hub._last_picked_pet_id or hub.current_pet.id
            elif isinstance(existing.get("last_pet"), str):
                payload["last_pet"] = existing["last_pet"]
            if hub._desktop_shortcut_created or bool(existing.get("desktop_shortcut_created", False)):
                payload["desktop_shortcut_created"] = True
            hub.settings_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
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

    def _get_work_area(self, force: bool = False) -> tuple[int, int, int, int]:
        now = time.monotonic()
        if force or self._cached_work_area is None or (now - self._work_area_ts) >= 0.5:
            self._cached_work_area = get_work_area(self.root)
            self._work_area_ts = now
        return self._cached_work_area

    def _window_size(self) -> tuple[int, int]:
        cw, ch = self._canvas_size()
        if not self._bubble_visible:
            return (cw, ch)
        self.root.update_idletasks()
        win_w = max(cw, self.root.winfo_reqwidth())
        win_h = max(ch, self.root.winfo_reqheight())
        return (win_w, win_h)

    def _clamp_anchor(self, cx: float, bottom_y: float) -> tuple[float, float]:
        w_left, w_top, w_right, w_bottom = self._get_work_area()
        cw, ch = self._canvas_size()
        min_cx = w_left + cw / 2.0 + 8.0
        max_cx = max(min_cx, w_right - cw / 2.0 - 8.0)
        min_by = w_top + ch + 8.0
        max_by = max(min_by, float(w_bottom))
        return (max(min_cx, min(max_cx, cx)), max(min_by, min(max_by, bottom_y)))

    def _sync_geometry_from_anchor(self) -> None:
        """Position root window from (_pet_cx, _pet_bottom_y) so bubbles never move the pet."""
        work_area = self._get_work_area()
        win_w, win_h = self._window_size()
        raw_x = int(round(self._pet_cx - win_w / 2.0))
        raw_y = int(round(self._pet_bottom_y - win_h))
        cx, cy = clamp_position(raw_x, raw_y, win_w, win_h, work_area)
        if self._last_geom_pos != (cx, cy):
            self._last_geom_pos = (cx, cy)
            self._last_geom_pos = (cx, cy)
        self.root.geometry(f"+{cx}+{cy}")

    def _stop_motion(self, new_state: str = "idle") -> None:
        """Stop all movement and lock the pet onto its current spot."""
        self.state = new_state
        self.vx = 0.0
        self.vy = 0.0
        self._walk_target = None
        self._backflip_start_ts = None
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
        w_left, _, w_right, w_bottom = self._get_work_area(force=True)
        cw, _ = self._canvas_size()
        if self._spawn_offset_ratio is not None:
            usable_w = max(120.0, (w_right - w_left) - cw - 80.0)
            self._pet_cx = w_left + cw / 2.0 + 40.0 + usable_w * self._spawn_offset_ratio
        else:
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
        hub = self._hub()
        new_lang = "en" if hub.lang == "zh-TW" else "zh-TW"
        for win in self.all_pet_windows():
            win.lang = new_lang
            win.root.title(win._t("app_title", name=win._pet_name()))
        self._save_settings()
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
        hub = self._hub()
        active_ids = {win.current_pet.id for win in self.all_pet_windows()}
        items: list[BubbleAction] = []
        for pet in self.pets:
            tag = "★" if pet.id == self.current_pet.id else ("◆" if pet.category == "anime" else "●")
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
        if len(active_ids) < len(self.pets):
            items.append(
                BubbleAction(
                    "+",
                    self._t("bubble_summon_all", count=len(self.pets)),
                    "#EBFBEE",
                    "#D3F9D8",
                    "#2F9E44",
                    "#2B8A3E",
                    self.summon_all_pets,
                )
            )
        if hub.companions:
            items.append(
                BubbleAction(
                    "−",
                    self._t("bubble_dismiss_others"),
                    "#FFF0F6",
                    "#FFDEEB",
                    "#D6336C",
                    "#A61E4D",
                    self.dismiss_companions,
                )
            )
        items.append(
            BubbleAction(
                "🖥",
                self._t("bubble_shortcut"),
                "#EDF2FF",
                "#DBE4FF",
                "#4C6EF5",
                "#364FC7",
                self.create_desktop_icon,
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

    def create_desktop_icon(self, *, announce: bool = True) -> None:
        """Create Desktop Pet.lnk on Windows Desktop with Kuro's pixel icon."""
        hub = self._hub()
        try:
            create_desktop_shortcut(hub.pets_dir)
            hub._desktop_shortcut_created = True
            hub._save_settings()
            if announce:
                self.show_bubble(self._t("shortcut_created_msg"))
        except Exception:
            if announce:
                self.show_bubble(self._t("shortcut_failed_msg"))

    def _on_press(self, event: tk.Event) -> None:
        if self.bubble_menu.is_open:
            self.bubble_menu.close()
        self._drag_offset = (event.x, event.y)
        self._dragging = False

    def _on_drag(self, event: tk.Event) -> None:
        self._dragging = True
        work_area = self._get_work_area(force=True)
        win_w, win_h = self._window_size()
        raw_x = event.x_root - self._drag_offset[0]
        raw_y = event.y_root - self._drag_offset[1]
        cx, cy = clamp_position(raw_x, raw_y, win_w, win_h, work_area)
        self._pet_cx, self._pet_bottom_y = self._clamp_anchor(
            cx + win_w / 2.0, float(cy + win_h)
        )
        self._last_geom_pos = (cx, cy)
        self.root.geometry(f"+{cx}+{cy}")
        if self.state == "sleep":
            self.wake_up()
        if "drag" in self.current_pet.sprites:
            if self.state != "drag":
                self._stop_motion("drag")
                self._redraw()
                self._reschedule_animation(self._current_anim_delay())
        else:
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
        ground_by = float(self._get_work_area(force=True)[3])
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
        else:
            was_sleeping = self.state == "sleep"
            if was_sleeping:
                self._sleep_until = None
                self.show_bubble(random.choice(self._pet_quotes("click")))
            self.last_interaction = time.monotonic()
            if self._pet_bottom_y < ground_by - 4.0:
                self._stop_motion("fall")
                self.vy = 45.0
                self._last_motion_ts = time.monotonic()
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
        self._spawn_fx("♥", "#FF5C8A", fx_name="heart")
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
        treat_fx = FEED_FX_MAP.get(self.current_pet.id, "sparkle")
        self._spawn_fx("★", "#FFB703", fx_name=treat_fx, dx=-24)
        accent_fx = "wisp" if self.current_pet.id == "kuro-neko-spirit" else "sparkle"
        self._spawn_fx("✦", "#80FFDB", fx_name=accent_fx, dx=26, dy=-2)
        self._redraw()
        self._reschedule_animation(self._current_anim_delay())

    def start_sleep(self) -> None:
        """Put the pet to sleep for a configured or random 5/10/15-min period (click or drag to wake early)."""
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
        """Wake the sleeping pet when clicked, dragged, or timer expires."""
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
            old_pet = self.current_pet
            for win in self.all_pet_windows():
                if win is not self and win.current_pet.id == pet_id:
                    win._apply_pet(old_pet, announce=False)
                    break
            self._apply_pet(self.pet_map[pet_id], announce=True)
            hub = self._hub()
            hub._last_picked_pet_id = pet_id
            self._behavior_until = time.monotonic() + 2.2
            self._reschedule_animation(self._current_anim_delay())
            self._save_settings()

    def summon_companion(
        self,
        pet_id: str,
        *,
        save: bool = True,
        offset_ratio: float | None = None,
    ) -> DesktopPetApp | None:
        hub = self._hub()
        if pet_id not in hub.pet_map:
            return None
        if any(win.current_pet.id == pet_id for win in hub.all_pet_windows()):
            return None
        ratio = offset_ratio if offset_ratio is not None else random.uniform(0.15, 0.72)
        companion = DesktopPetApp(
            hub.pets_dir,
            initial_pet_id=pet_id,
            scale=hub.scale,
            lang=hub.lang,
            master_app=hub,
            spawn_offset_ratio=ratio,
        )
        hub.companions.append(companion)
        return companion

    def summon_all_pets(self, *, announce: bool = True, save: bool = True) -> list[DesktopPetApp]:
        hub = self._hub()
        active_ids = {win.current_pet.id for win in hub.all_pet_windows()}
        missing = [p.id for p in hub.pets if p.id not in active_ids]
        created: list[DesktopPetApp] = []
        for idx, pid in enumerate(missing):
            ratio = 0.20 + 0.50 * (idx / max(1, len(missing))) if len(missing) > 1 else 0.32
            comp = hub.summon_companion(pid, save=False, offset_ratio=ratio)
            if comp is not None:
                created.append(comp)
        if announce:
            self.show_bubble(self._t("summoned_all_msg"))
        return created

    def dismiss_companions(self, *, save: bool = True) -> None:
        hub = self._hub()
        if self.master_app is not None:
            # Keep the clicked window's pet on the primary hub before dismissing companions.
            clicked_pet = self.current_pet
            if hub.current_pet.id != clicked_pet.id:
                hub._apply_pet(clicked_pet, announce=False)
            hub._last_picked_pet_id = clicked_pet.id
        for comp in list(hub.companions):
            comp._destroy_window_only()
        hub.companions.clear()
        if save:
            hub._save_settings()
        hub.show_bubble(hub._t("dismissed_others_msg"))

    def reload_pets(self) -> None:
        hub = self._hub()
        pets, errors = discover_pets(hub.pets_dir)
        if pets:
            for win in hub.all_pet_windows():
                clear_sprite_cache(win.canvas)
                win._fx_photo_cache.clear()
                win.pets = pets
                win.pet_map = {p.id: p for p in pets}
                if win.current_pet.id in win.pet_map:
                    win._apply_pet(win.pet_map[win.current_pet.id])
            self.show_bubble(self._t("loaded_pets", count=len(pets)))
        if errors:
            details = "\n".join(f"- {p.name}: {err}" for p, err in errors)
            messagebox.showwarning(self._t("warnings_title"), details)

    def _draw_styled_chatbox(self, text: str) -> None:
        """Render the Style B soft cloud-pill speech bubble with two floating dots."""
        style = self.current_pet.chat_style
        bc = self.bubble_canvas
        bc.delete("all")

        font = ("Microsoft JhengHei UI", 9, "bold")
        pad_x = 16
        pad_y = 9
        max_text_w = 188
        badge = style.badge.strip()

        bw = 0
        bh = 0
        if badge:
            badge_tmp = bc.create_text(0, 0, text=badge, font=font, anchor=tk.NW)
            bx_min, by_min, bx_max, by_max = bc.bbox(badge_tmp)
            bc.delete(badge_tmp)
            bw = max(8, bx_max - bx_min)
            bh = max(12, by_max - by_min)

        txt_tmp = bc.create_text(
            0,
            0,
            text=text,
            font=font,
            width=max_text_w,
            anchor=tk.NW,
        )
        tx_min, ty_min, tx_max, ty_max = bc.bbox(txt_tmp)
        bc.delete(txt_tmp)

        tw = max(44, tx_max - tx_min)
        th = max(18, ty_max - ty_min)
        gap = 5 if badge else 0
        content_w = bw + gap + tw
        content_h = max(bh, th)

        box_w = max(int(content_w + pad_x * 2), 92)
        box_h = max(int(content_h + pad_y * 2), 34)
        total_w = box_w + 6

        bx0 = 3.0
        by0 = 2.0
        bx1 = float(total_w - 3)
        by1 = by0 + float(box_h)
        mid_x = total_w / 2.0

        # Style B: two soft circular thought dots tapering below the cloud pill
        r1 = 5.0
        dot1_cy = by1 + 3.0 + 4.0 + r1
        r2 = 3.5
        dot2_cx = mid_x + 7.0
        dot2_cy = dot1_cy + r1 + 3.0 + r2
        total_h = int(math.ceil(dot2_cy + r2 + 3.0))

        bc.config(width=total_w, height=total_h)

        # Crisp sticker drop-lip beneath the capsule
        shadow_pts = _pill_bubble_points(bx0, by0 + 3.0, bx1, by1 + 3.0, radius=20.0)
        bc.create_polygon(
            *shadow_pts,
            smooth=False,
            fill=style.border,
            outline="",
            tags=("chat_shadow",),
        )

        pill_pts = _pill_bubble_points(bx0, by0, bx1, by1, radius=20.0)
        bc.create_polygon(
            *pill_pts,
            smooth=False,
            fill=style.bg,
            outline=style.border,
            width=2,
            tags=("chat_pill",),
        )

        start_x = (total_w - content_w) / 2.0
        center_y = by0 + (by1 - by0) / 2.0
        if badge:
            bc.create_text(
                start_x + bw / 2.0,
                center_y,
                text=badge,
                fill=style.accent,
                font=font,
                tags=("chat_badge",),
            )

        bc.create_text(
            start_x + bw + gap + tw / 2.0,
            center_y,
            text=text,
            fill=style.fg,
            font=font,
            width=max_text_w,
            justify=tk.CENTER,
            tags=("chat_text",),
        )

        bc.create_oval(
            mid_x - r1,
            dot1_cy - r1,
            mid_x + r1,
            dot1_cy + r1,
            fill=style.bg,
            outline=style.border,
            width=2,
            tags=("chat_dot_1",),
        )
        bc.create_oval(
            dot2_cx - r2,
            dot2_cy - r2,
            dot2_cx + r2,
            dot2_cy + r2,
            fill=style.bg,
            outline=style.border,
            width=2,
            tags=("chat_dot_2",),
        )

    def show_bubble(self, text: str, duration_ms: int = 2800) -> None:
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

    def _load_fx_photo(self, fx_name: str) -> object | None:
        if not HAS_PIL:
            return None
        key = (fx_name, self.scale)
        cached = self._fx_photo_cache.get(key)
        if cached is not None:
            return cached
        fx_path = self.pets_dir / "shared_fx" / f"{fx_name}.png"
        if not fx_path.is_file():
            return None
        with Image.open(fx_path) as raw:
            img = raw.convert("RGBA")
        target_px = max(16, int(round(32 * self.scale)))
        img = img.resize((target_px, target_px), Image.Resampling.NEAREST)
        r, g, b, a = img.split()
        a = a.point(lambda p: 255 if p >= 110 else 0)
        img = Image.merge("RGBA", (r, g, b, a))
        photo = ImageTk.PhotoImage(img)
        self._fx_photo_cache[key] = photo
        return photo

    def _spawn_fx(
        self,
        symbol: str,
        color: str,
        *,
        fx_name: str | None = None,
        dx: int | None = None,
        dy: int = 0,
    ) -> None:
        w = int(self.current_pet.canvas_size[0] * self.scale)
        raw_x = w * 0.5 + (dx if dx is not None else random.randint(-22, 22)) * self.scale
        x_pos = max(20.0 * self.scale, min(w - 20.0 * self.scale, raw_x))
        y_pos = max(36.0 * self.scale, (46.0 + dy) * self.scale)
        photo = self._load_fx_photo(fx_name) if fx_name else None
        if photo is not None:
            item = self.canvas.create_image(x_pos, y_pos, image=photo)  # type: ignore[arg-type]
            self._fx_refs[item] = photo
        else:
            item = self.canvas.create_text(
                x_pos,
                y_pos,
                text=symbol,
                fill=color,
                font=("Segoe UI", int(14 * self.scale), "bold"),
            )
        self._fx_items.append(item)
        self._animate_fx(item, 0)

    def _animate_fx(self, item: int, step: int) -> None:
        if item not in self._fx_items:
            return
        if step >= 96:
            self._remove_fx(item)
            return
        try:
            if step > 0:
                ease = max(0.05, 0.24 * (1.0 - step / 110.0))
                self.canvas.move(item, 0, -ease * self.scale)
            self.root.after(self.FX_TICK_MS, lambda i=item, s=step + 1: self._animate_fx(i, s))
        except tk.TclError:
            self._remove_fx(item)

    def _remove_fx(self, item: int) -> None:
        try:
            self.canvas.delete(item)
        except tk.TclError:
            pass
        self._fx_refs.pop(item, None)
        if item in self._fx_items:
            self._fx_items.remove(item)

    def _redraw(self) -> None:
        bob = 0.0
        has_idle_sprites = len(self.current_pet.sprites.get("idle", [])) > 1
        if self.state == "idle" and not has_idle_sprites:
            bob = self.current_pet.behavior.idle_bob * (1 if self.frame_index % 2 else -1) * 0.5
        elif self.state == "happy" and len(self.current_pet.sprites.get("happy", [])) <= 1:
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
                custom_delays = self.RARE_IDLE_DELAYS.get(self.current_pet.id)
                if custom_delays is not None:
                    return custom_delays.get(self.frame_index, 140)
                # Smooth 4-frame screen interaction fallback: ready -> leap -> hold press -> land
                if self.frame_index == 4:
                    return 750
                return 140
            if self.frame_index >= 2:
                return 1400
            return 1100
        if self.state == "sleep":
            sleep_frames = self.current_pet.sprites.get("sleep") or []
            if len(sleep_frames) >= 4 and (self.frame_index % len(sleep_frames)) == 2:
                return 600  # Gentle pause at inhale peak & dream bubble
            return 450 if len(sleep_frames) > 1 else max(900, behavior.idle_interval_ms)
        if self.state == "drag":
            return 180
        if self.state == "fall":
            return 200
        if self.state == "land":
            return 110 if self.frame_index == 0 else 130
        if self.state == "happy":
            happy_frames = self.current_pet.sprites.get("happy") or []
            if len(happy_frames) >= 4:
                return (120, 150, 240, 160)[self.frame_index % len(happy_frames)]
            return max(80, behavior.frame_interval_ms)
        if self.state == "pet":
            return 260
        if self.state == "walk":
            return max(80, behavior.frame_interval_ms)
        if self.state == "feed":
            feed_frames = self.current_pet.sprites.get("feed") or []
            if len(feed_frames) >= 4:
                return 750 if (self.frame_index % len(feed_frames)) == len(feed_frames) - 1 else 450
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
                if self.current_pet.id == "kuro-neko-spirit":
                    if self.frame_index == 3:
                        w_left, _, w_right, w_bottom = self._get_work_area()
                        cw, _ = self._canvas_size()
                        min_cx = w_left + cw / 2.0 + 12.0
                        max_cx = max(min_cx, w_right - cw / 2.0 - 12.0)
                        dir_sign = 1.0 if self.facing_left else -1.0
                        leap = 40.0 * self.scale
                        self._backflip_start_ts = time.monotonic()
                        self._backflip_origin_cx = self._pet_cx
                        self._backflip_target_cx = max(
                            min_cx, min(max_cx, self._pet_cx + dir_sign * leap)
                        )
                        self._backflip_ground_y = float(w_bottom)
                    elif self.frame_index == 8 and self._backflip_start_ts is not None:
                        self._backflip_start_ts = None
                        self._pet_cx, self._pet_bottom_y = self._clamp_anchor(
                            self._backflip_target_cx, self._backflip_ground_y
                        )
                        self._sync_geometry_from_anchor()
            else:
                if self._backflip_start_ts is not None:
                    self._backflip_start_ts = None
                    self._pet_cx, self._pet_bottom_y = self._clamp_anchor(
                        self._backflip_target_cx, self._backflip_ground_y
                    )
                    self._sync_geometry_from_anchor()
                self.frame_index = 0
            return

        if self.frame_index == 1:
            self.frame_index = 0
            return

        now = time.monotonic()
        cooldown_sec = 16.0 if self._rare_idle_count == 0 else 65.0
        chance = 0.35 if self._rare_idle_count == 0 else 0.22
        if count >= 3 and (now - self._last_rare_idle) >= cooldown_sec and random.random() < chance:
            self.frame_index = 2
            self._last_rare_idle = now
            self._rare_idle_count += 1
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
        elif self.state == "happy":
            happy_frames = self.current_pet.sprites.get("happy") or []
            if len(happy_frames) >= 4:
                if self.frame_index + 1 < len(happy_frames):
                    self.frame_index += 1
                else:
                    self._stop_motion("idle")
                    self._behavior_until = time.monotonic() + 3.0
            else:
                self.frame_index += 1
        elif self.state == "feed":
            feed_frames = self.current_pet.sprites.get("feed") or []
            if len(feed_frames) >= 4:
                if self.frame_index + 1 < len(feed_frames):
                    self.frame_index += 1
                else:
                    self._stop_motion("idle")
                    self._behavior_until = time.monotonic() + 3.0
            else:
                self.frame_index += 1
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
        """Smooth ~120 FPS dt-normalized walking, backflip & gravity fall/land; stays still when stopped."""
        now = time.monotonic()
        elapsed = now - self._last_motion_ts
        self._last_motion_ts = now
        dt = (self.MOTION_TICK_MS / 1000.0) if elapsed < 0.002 else min(0.045, elapsed)
        scale30 = dt / 0.033

        w_left, _, w_right, w_bottom = self._get_work_area()
        cw, _ = self._canvas_size()
        min_cx = w_left + cw / 2.0 + 12.0
        max_cx = max(min_cx, w_right - cw / 2.0 - 12.0)
        ground_by = float(w_bottom)

        if not self._dragging:
            moved = False
            if (
                self.state == "idle"
                and self.current_pet.id == "kuro-neko-spirit"
                and self._backflip_start_ts is not None
                and self.frame_index in (3, 4, 5, 6, 7)
            ):
                u = min(1.0, max(0.0, (now - self._backflip_start_ts) / 0.465))
                arc_h = 56.0 * self.scale * 4.0 * u * (1.0 - u)
                horiz_t = 1.0 - (1.0 - u) ** 1.3
                cx = (
                    self._backflip_origin_cx
                    + (self._backflip_target_cx - self._backflip_origin_cx) * horiz_t
                )
                self._pet_cx, self._pet_bottom_y = self._clamp_anchor(
                    cx, self._backflip_ground_y - arc_h
                )
                moved = True
            # Float/fall smoothly back down onto the black taskbar when released above it.
            elif self._pet_bottom_y < ground_by:
                if self.state == "fall":
                    self.vy = min(360.0, max(45.0, self.vy + 310.0 * dt))
                    step = self.vy * dt
                else:
                    step = 280.0 * dt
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
                speed_scale = 1.0
                if self._walk_target is not None:
                    tx, _ = self._walk_target
                    speed_scale = max(0.45, min(1.0, abs(tx - self._pet_cx) / 22.0))
                next_cx = self._pet_cx + self.vx * scale30 * speed_scale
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
                        self._behavior_until = time.monotonic() + random.uniform(9.0, 16.0)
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
        elif self._dragging or self.state in ("drag", "fall", "land") or (
            self.state == "idle" and self.frame_index >= 2
        ):
            pass
        elif self.auto_sleep_min > 0.0 and (now - self.last_interaction) >= self.auto_sleep_min * 60.0:
            self.start_sleep()
        elif now >= self._behavior_until:
            if not self._first_stroll_done:
                self._first_stroll_done = True
                self._start_walk()
            elif self.state in ("happy", "pet", "feed", "walk"):
                self._stop_motion("idle")
                self._behavior_until = now + random.uniform(9.0, 16.0)
                self._redraw()
                self._reschedule_animation(self._current_anim_delay())
            else:
                if random.random() < self.current_pet.behavior.move_chance:
                    self._start_walk()
                else:
                    self._behavior_until = now + random.uniform(7.5, 13.0)
                    if now - self._last_idle_chat >= 30.0:
                        self._last_idle_chat = now
                        self.show_bubble(random.choice(self._pet_quotes("idle")))

        if self.master_app is None:
            self._check_pet_interactions(now)

        self._behavior_job = self.root.after(800, self._tick_behavior)

    def _check_pet_interactions(self, now: float) -> None:
        windows = self.all_pet_windows()
        if len(windows) < 2:
            return
        for i in range(len(windows)):
            for j in range(i + 1, len(windows)):
                a = windows[i]
                b = windows[j]
                if a._dragging or b._dragging:
                    continue
                if a.state not in ("idle", "walk") or b.state not in ("idle", "walk"):
                    continue
                if abs(a._pet_bottom_y - b._pet_bottom_y) > 12.0:
                    continue
                if abs(a._pet_cx - b._pet_cx) > 115.0:
                    continue
                pair_key = tuple(sorted((a.current_pet.id, b.current_pet.id)))
                if (now - a._last_social_ts) < 16.0 or (now - b._last_social_ts) < 16.0:
                    continue
                if (now - self._pair_cooldowns.get(pair_key, 0.0)) < 22.0:
                    continue

                self._pair_cooldowns[pair_key] = now
                a._last_social_ts = now
                b._last_social_ts = now
                a.facing_left = a._pet_cx > b._pet_cx
                b.facing_left = b._pet_cx > a._pet_cx
                a._stop_motion("idle")
                b._stop_motion("idle")
                a._behavior_until = now + 4.2
                b._behavior_until = now + 4.2
                a._redraw()
                b._redraw()
                a._reschedule_animation(a._current_anim_delay())
                b._reschedule_animation(b._current_anim_delay())

                a._spawn_fx("♥", "#FF5C8A", fx_name="heart")
                b_fx = "wisp" if b.current_pet.id == "kuro-neko-spirit" else "sparkle"
                b._spawn_fx("✦", "#FFD166", fx_name=b_fx)

                line_a, line_b = get_pair_greeting(self.lang, a.current_pet.id, b.current_pet.id)
                a.show_bubble(line_a, duration_ms=4200)

                def _reply(target: DesktopPetApp = b, msg: str = line_b) -> None:
                    if target.root.winfo_exists():
                        target.show_bubble(msg, duration_ms=4200)

                self.root.after(850, _reply)
                return

    def _destroy_window_only(self) -> None:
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
        self._fx_items.clear()
        self._fx_refs.clear()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def quit(self) -> None:
        """Cancel pending scheduled callbacks and close this pet (or entire app if primary)."""
        if self.master_app is not None:
            if self in self.master_app.companions:
                self.master_app.companions.remove(self)
                if self.master_app._load_companions_enabled:
                    self.master_app._save_settings()
            self._destroy_window_only()
            return

        if self._remember_pet_enabled:
            self._save_settings()
        for comp in list(self.companions):
            comp._destroy_window_only()
        self.companions.clear()
        self._destroy_window_only()

    def run(self) -> None:
        self.root.mainloop()
