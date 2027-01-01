"""Unit tests for Desktop Pet Platform models and validation."""

import tempfile
import unittest
from pathlib import Path

from pet_platform.bubble_menu import compute_bubble_positions
from pet_platform.models import PetValidationError, discover_pets, validate_pet_dict
from pet_platform.window import clamp_position


class PetPlatformTests(unittest.TestCase):
    def test_starter_pets_validate(self) -> None:
        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        pets, errors = discover_pets(pets_dir)
        self.assertEqual(errors, [])
        ids = {p.id for p in pets}
        self.assertIn("mochi-shiba", ids)
        self.assertIn("kuro-neko-spirit", ids)

    def test_invalid_category_rejected(self) -> None:
        sample = {
            "id": "bad-pet",
            "name": "Bad",
            "category": "robot",
            "species": "Bot",
            "origin": "Test",
            "created_date": "2026-12-25",
            "description": "Invalid category test",
            "quotes": {k: ["hi"] for k in ("idle", "click", "feed", "pet", "sleep")},
            "frames": {
                k: [[{"type": "oval", "coords": [10, 10, 50, 50], "fill": "#FFFFFF"}]]
                for k in ("idle", "walk", "happy", "sleep")
            },
        }
        with self.assertRaises(PetValidationError):
            validate_pet_dict(sample, expected_id="bad-pet")

    def test_directory_id_mismatch_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pet_dir = Path(tmp) / "folder-a"
            pet_dir.mkdir()
            (pet_dir / "pet.json").write_text(
                '{"id":"folder-b","name":"A","category":"normal","species":"Cat",'
                '"origin":"Test","created_date":"2026-12-25","description":"Test",'
                '"quotes":{"idle":["a"],"click":["a"],"feed":["a"],"pet":["a"],"sleep":["a"]},'
                '"frames":{"idle":[[{"type":"oval","coords":[0,0,20,20]}]],"walk":[[{"type":"oval","coords":[0,0,20,20]}]],"happy":[[{"type":"oval","coords":[0,0,20,20]}]],"sleep":[[{"type":"oval","coords":[0,0,20,20]}]]}}',
                encoding="utf-8",
            )
            pets, errors = discover_pets(Path(tmp))
            self.assertEqual(pets, [])
            self.assertEqual(len(errors), 1)

    def test_clamp_position_respects_taskbar_work_area(self) -> None:
        work_area = (0, 0, 1536, 824)
        cx, cy = clamp_position(1480, 760, 140, 140, work_area)
        self.assertEqual((cx, cy), (1396, 684))
        self.assertLessEqual(cy + 140, 824)

    def test_bubble_positions_stay_above_taskbar(self) -> None:
        import math

        work_area = (0, 0, 1536, 824)
        bubble_d = 44
        pts = compute_bubble_positions(
            count=6,
            center_x=1400,
            center_y=750,
            radius_x=102,
            radius_y=102,
            bubble_w=bubble_d,
            bubble_h=bubble_d,
            work_area=work_area,
        )
        self.assertEqual(len(pts), 6)
        for bx, by in pts:
            self.assertGreaterEqual(bx - bubble_d / 2, 0)
            self.assertLessEqual(bx + bubble_d / 2, 1536)
            self.assertLessEqual(by + bubble_d / 2, 824)
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                dist = math.hypot(pts[j][0] - pts[i][0], pts[j][1] - pts[i][1])
                self.assertGreaterEqual(dist, bubble_d + 8)

    def test_kuro_png_sprites_discovered(self) -> None:
        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        pets, errors = discover_pets(pets_dir)
        self.assertEqual(errors, [])
        kuro = next(p for p in pets if p.id == "kuro-neko-spirit")
        for state in ("idle", "walk", "happy", "sleep"):
            self.assertIn(state, kuro.sprites)
            self.assertTrue(kuro.sprites[state][0].is_file())

    def test_bilingual_pet_localization(self) -> None:
        from pet_platform.i18n import tr

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        pets, _ = discover_pets(pets_dir)
        for pet in pets:
            self.assertIn("zh-TW", pet.i18n)
            self.assertNotEqual(pet.localized_text("zh-TW", "name"), "")
            self.assertNotEqual(pet.localized_quotes("zh-TW", "idle"), [])
        self.assertEqual(tr("en", "bubble_quit"), "Quit")
        self.assertEqual(tr("zh-TW", "bubble_quit"), "離開")

    def test_character_chat_styles_and_idle_pacing(self) -> None:
        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        pets, _ = discover_pets(pets_dir)
        by_id = {p.id: p for p in pets}
        self.assertEqual(by_id["kuro-neko-spirit"].chat_style.badge, "☽")
        self.assertEqual(by_id["mochi-shiba"].chat_style.badge, "🐾")
        self.assertEqual(by_id["yuzu-capybara"].chat_style.badge, "♨")
        self.assertNotEqual(by_id["kuro-neko-spirit"].chat_style.bg, by_id["mochi-shiba"].chat_style.bg)
        for p in pets:
            self.assertGreaterEqual(p.behavior.idle_interval_ms, 2400)

    def test_idle_2_is_rate_limited(self) -> None:
        import time
        from pet_platform.window import DesktopPetApp

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        app = DesktopPetApp(pets_dir, initial_pet_id="kuro-neko-spirit")
        try:
            app.frame_index = 0
            app._last_rare_idle = time.monotonic()
            for _ in range(10):
                app._advance_idle_frame()
                self.assertNotEqual(app.frame_index, 2)

            # Once triggered, idle_2 must step smoothly through 2 -> ... -> 9 -> 0
            # and land backward at the new spot without snapping back like a magnet.
            app.facing_left = False
            app._pet_cx = 500.0
            cx_before = app._pet_cx
            app.frame_index = 2
            seq = [app.frame_index]
            delays = [app._current_anim_delay()]
            for _ in range(8):
                app._advance_idle_frame()
                seq.append(app.frame_index)
                delays.append(app._current_anim_delay())
                if app.frame_index == 5:
                    app._backflip_start_ts = time.monotonic() - 0.2325
                    app._tick_motion()
                    self.assertLess(app._pet_bottom_y, app._backflip_ground_y - 40.0)
                    self.assertLess(app._pet_cx, cx_before)
                elif app.frame_index == 8:
                    # Grounded touchdown squash already locks cleanly at backward landing spot
                    self.assertEqual(app._pet_bottom_y, app._backflip_ground_y)
                    self.assertIsNone(app._backflip_start_ts)
            self.assertEqual(seq, [2, 3, 4, 5, 6, 7, 8, 9, 0])
            self.assertEqual(delays[:8], [125, 95, 90, 115, 90, 85, 135, 210])
            self.assertLess(app._pet_cx, cx_before - 30.0)
            self.assertEqual(app._pet_bottom_y, app._backflip_ground_y)

            # After the first backflip, cooldown rises to 65s so it isn't too frequent
            app.frame_index = 0
            app._rare_idle_count = 1
            app._last_rare_idle = time.monotonic() - 25.0
            for _ in range(15):
                app._advance_idle_frame()
                self.assertNotEqual(app.frame_index, 2)

            app.switch_pet("mochi-shiba")
            app.frame_index = 2
            mochi_seq = [app.frame_index]
            mochi_delays = [app._current_anim_delay()]
            for _ in range(8):
                app._advance_idle_frame()
                mochi_seq.append(app.frame_index)
                mochi_delays.append(app._current_anim_delay())
            self.assertEqual(mochi_seq, [2, 3, 4, 5, 6, 7, 8, 9, 0])
            self.assertEqual(mochi_delays[:8], [135, 115, 145, 220, 125, 130, 160, 220])
            self.assertIsNone(app._backflip_start_ts)

            app.switch_pet("yuzu-capybara")
            app.frame_index = 2
            yuzu_seq = [app.frame_index]
            yuzu_delays = [app._current_anim_delay()]
            for _ in range(8):
                app._advance_idle_frame()
                yuzu_seq.append(app.frame_index)
                yuzu_delays.append(app._current_anim_delay())
            self.assertEqual(yuzu_seq, [2, 3, 4, 5, 6, 7, 8, 9, 0])
            self.assertEqual(yuzu_delays[:8], [140, 115, 120, 150, 140, 240, 150, 220])
        finally:
            app.quit()

    def test_16_frame_walk_and_115ms_delay(self) -> None:
        from PIL import Image
        import numpy as np
        from pet_platform.models import _sprite_sort_key
        from pet_platform.window import DesktopPetApp

        self.assertLess(_sprite_sort_key(Path("walk_2.png")), _sprite_sort_key(Path("walk_10.png")))
        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        pets, errors = discover_pets(pets_dir)
        self.assertEqual(errors, [])
        for p in pets:
            self.assertEqual(len(p.sprites["idle"]), 10)
            self.assertEqual(len(p.sprites["walk"]), 16)
            self.assertEqual(len(p.sprites["sleep"]), 4)
            self.assertEqual(len(p.sprites["fall"]), 2)
            self.assertEqual(len(p.sprites["land"]), 2)
            self.assertEqual(len(p.sprites["pet"]), 2)
            self.assertEqual(len(p.sprites["feed"]), 4)
            self.assertEqual([f.name for f in p.sprites["walk"]], [f"walk_{i}.png" for i in range(16)])
            # Guard against blank horizontal cut seams across every sprite frame
            for st_files in p.sprites.values():
                for sp_path in st_files:
                    with Image.open(sp_path) as im:
                        arr = np.array(im.convert("RGBA"))
                    ys, _ = np.where(arr[:, :, 3] > 0)
                    counts = [int((arr[y, :, 3] > 0).sum()) for y in range(int(ys.min()), int(ys.max()) + 1)]
                    for i in range(1, len(counts) - 1):
                        self.assertFalse(
                            counts[i] == 0 and counts[i - 1] >= 40 and counts[i + 1] >= 40,
                            f"Blank horizontal seam detected in {sp_path}",
                        )

        app = DesktopPetApp(pets_dir, initial_pet_id="kuro-neko-spirit")
        try:
            app.state = "walk"
            self.assertEqual(app._current_anim_delay(), 115)
        finally:
            app.quit()

    def test_2d_walk_moves_and_stop_stays_on_same_spot(self) -> None:
        from pet_platform.window import DesktopPetApp

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        app = DesktopPetApp(pets_dir, initial_pet_id="kuro-neko-spirit")
        try:
            app.root.update()
            cx0, by0 = app._pet_cx, app._pet_bottom_y
            # Showing and hiding a bubble while stopped must NOT shift the pet anchor,
            # and must render Style B's cloud pill + two floating dots.
            app.show_bubble("Testing stationary spot")
            app.root.update()
            for tag in ("chat_pill", "chat_badge", "chat_text", "chat_dot_1", "chat_dot_2"):
                self.assertTrue(app.bubble_canvas.find_withtag(tag), f"Missing Style B item: {tag}")
            app._hide_bubble()
            app.root.update()
            self.assertEqual((app._pet_cx, app._pet_bottom_y), (cx0, by0))

            # ~120 FPS motion cadence (8ms ticks): 10 ticks ~= 80ms walk distance
            self.assertEqual(app.MOTION_TICK_MS, 8)
            app._start_walk()
            for _ in range(10):
                app._tick_motion()
            self.assertGreater(abs(app._pet_cx - cx0), 3.0)
            self.assertEqual(app._pet_bottom_y, by0)

            app._stop_motion("idle")
            sx, sy = app._pet_cx, app._pet_bottom_y
            self.assertEqual((app.vx, app.vy), (0.0, 0.0))
            for _ in range(10):
                app._tick_motion()
            self.assertEqual((app._pet_cx, app._pet_bottom_y), (sx, sy))
        finally:
            app.quit()

    def test_ground_alignment_and_gravity_settle_on_taskbar(self) -> None:
        from pet_platform.renderer import _ground_pad_px
        from pet_platform.window import DesktopPetApp, get_work_area

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        app = DesktopPetApp(pets_dir, initial_pet_id="kuro-neko-spirit")
        try:
            app.root.update()
            pad = _ground_pad_px(app.canvas, app.current_pet, 140, 140)
            self.assertAlmostEqual(pad, 10.0, places=1)

            wa = get_work_area(app.root)
            app._pet_bottom_y = wa[3] - 20.0
            for _ in range(10):
                app._tick_motion()
            self.assertEqual(app._pet_bottom_y, float(wa[3]))
        finally:
            app.quit()

    def test_sleep_until_click_and_timed_sleep(self) -> None:
        import math
        import time
        from pet_platform.window import DesktopPetApp

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        app = DesktopPetApp(pets_dir, initial_pet_id="kuro-neko-spirit")
        try:
            app.root.update()
            # 1) Default random sleep period (5, 10, or 15 mins); stays asleep until deadline or click
            app.sleep_duration_min = 0.0
            t_before = time.monotonic()
            app.start_sleep()
            self.assertEqual(app.state, "sleep")
            self.assertIsNotNone(app._sleep_until)
            sleep_sec = app._sleep_until - t_before  # type: ignore[operator]
            self.assertTrue(any(abs(sleep_sec - m * 60.0) < 2.0 for m in (5, 10, 15)))
            app._tick_behavior()
            self.assertEqual(app.state, "sleep")

            # 2) Grabbing/dragging or clicking the pet wakes it up
            app._dragging = True
            app._on_release(None)  # type: ignore[arg-type]
            self.assertNotEqual(app.state, "sleep")
            self.assertIsNone(app._sleep_until)

            app.start_sleep()
            self.assertEqual(app.state, "sleep")
            app._dragging = False
            app._on_release(None)  # type: ignore[arg-type]
            self.assertEqual(app.state, "idle")

            # 3) Timed sleep stays asleep until deadline, then wakes
            app.sleep_duration_min = 5.0
            app.start_sleep()
            self.assertEqual(app.state, "sleep")
            self.assertIsNotNone(app._sleep_until)
            app._sleep_until = time.monotonic() - 1.0
            app._tick_behavior()
            self.assertEqual(app.state, "idle")

            # 4) Auto-sleep when idle triggers after auto_sleep_min
            app.auto_sleep_min = 1.0
            app.last_interaction = time.monotonic() - 65.0
            app._tick_behavior()
            self.assertEqual(app.state, "sleep")

            # 5) 6-bubble right-click 3x2 menu stays non-overlapping (Timer & Gallery removed)
            app._show_bubble_menu(None)  # type: ignore[arg-type]
            app.root.update()
            self.assertEqual(app.bubble_menu.window.title(), "Desktop Pet Menu")  # type: ignore[union-attr]
            app._open_pet_switcher_bubbles()
            app.root.update()
            self.assertEqual(app.bubble_menu.sub_window.title(), "Desktop Pet Switcher")  # type: ignore[union-attr]
            centers = list(app.bubble_menu._circle_centers.values())
            self.assertEqual(len(centers), 6)
            min_d = min(
                math.hypot(centers[j][0] - centers[i][0], centers[j][1] - centers[i][1])
                for i in range(len(centers))
                for j in range(i + 1, len(centers))
            )
            self.assertGreaterEqual(min_d, 70.0)
            app.bubble_menu.close()
        finally:
            app.quit()

    def test_drag_release_resets_dragging_and_walks_normally(self) -> None:
        from types import SimpleNamespace
        from pet_platform.window import DesktopPetApp

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        app = DesktopPetApp(pets_dir, initial_pet_id="kuro-neko-spirit")
        try:
            app.root.update()
            app._start_walk()
            app._drag_offset = (20, 20)
            app._on_drag(SimpleNamespace(x_root=500, y_root=820))  # type: ignore[arg-type]
            self.assertTrue(app._dragging)
            app._on_release(None)  # type: ignore[arg-type]

            self.assertFalse(app._dragging)
            self.assertEqual(app.state, "idle")
            self.assertEqual((app.vx, app.vy), (0.0, 0.0))

            # Subsequent walk must actually move instead of walking in place
            cx_drop, by_drop = app._pet_cx, app._pet_bottom_y
            app._start_walk()
            for _ in range(10):
                app._tick_motion()
            self.assertGreater(abs(app._pet_cx - cx_drop), 3.0)

            # Dragging while asleep wakes pet up, clears _sleep_until, and resets _dragging
            app.start_sleep()
            self.assertEqual(app.state, "sleep")
            app._on_drag(SimpleNamespace(x_root=600, y_root=450))  # type: ignore[arg-type]
            self.assertNotEqual(app.state, "sleep")
            self.assertIsNone(app._sleep_until)
            app._on_release(None)  # type: ignore[arg-type]
            self.assertFalse(app._dragging)
            self.assertNotEqual(app.state, "sleep")
        finally:
            app.quit()

    def test_drag_up_triggers_fall_and_touchdown_triggers_land(self) -> None:
        from types import SimpleNamespace
        from pet_platform.window import DesktopPetApp, get_work_area

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        app = DesktopPetApp(pets_dir, initial_pet_id="kuro-neko-spirit")
        try:
            app.root.update()
            wa = get_work_area(app.root)
            app._drag_offset = (20, 20)
            app._on_drag(SimpleNamespace(x_root=500, y_root=300))  # type: ignore[arg-type]
            self.assertEqual(app.state, "drag")
            self.assertEqual(app._current_anim_delay(), 180)

            app._on_release(None)  # type: ignore[arg-type]
            self.assertEqual(app.state, "fall")

            # Fall smoothly until touchdown on the black taskbar
            for _ in range(350):
                app._tick_motion()
                if app._pet_bottom_y >= float(wa[3]):
                    break
            self.assertEqual(app._pet_bottom_y, float(wa[3]))
            self.assertEqual(app.state, "land")
            self.assertEqual(app.frame_index, 0)

            # land_0 -> land_1 -> idle
            app._tick_animation()
            self.assertEqual((app.state, app.frame_index), ("land", 1))
            app._tick_animation()
            self.assertEqual((app.state, app.frame_index), ("idle", 0))
        finally:
            app.quit()

    def test_pet_and_feed_use_distinct_states(self) -> None:
        from pet_platform.window import DesktopPetApp

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        app = DesktopPetApp(pets_dir, initial_pet_id="kuro-neko-spirit")
        try:
            app.root.update()
            app.interact_pet()
            self.assertEqual(app.state, "pet")
            self.assertEqual(app._current_anim_delay(), 260)

            app.interact_feed()
            self.assertEqual(app.state, "feed")
            self.assertEqual(app._current_anim_delay(), 450)
            app._tick_animation()
            self.assertEqual((app.state, app.frame_index), ("feed", 1))
            app._tick_animation()
            self.assertEqual((app.state, app.frame_index), ("feed", 2))
            app._tick_animation()
            self.assertEqual((app.state, app.frame_index), ("feed", 3))
            self.assertEqual(app._current_anim_delay(), 750)
            app._tick_animation()
            self.assertEqual((app.state, app.frame_index), ("idle", 0))

            app.start_sleep()
            self.assertEqual(app.state, "sleep")
            self.assertEqual(app._current_anim_delay(), 450)
            app.frame_index = 2
            self.assertEqual(app._current_anim_delay(), 600)

            for pet in app.pets:
                self.assertEqual(len(pet.sprites.get("drag", [])), 2)
                self.assertEqual(len(pet.sprites.get("feed", [])), 4)
                self.assertEqual(len(pet.sprites.get("happy", [])), 4)

            app._stop_motion("happy")
            self.assertEqual(app._current_anim_delay(), 120)
            app._tick_animation()
            self.assertEqual((app.state, app.frame_index), ("happy", 1))
            app._tick_animation()
            self.assertEqual((app.state, app.frame_index), ("happy", 2))
            self.assertEqual(app._current_anim_delay(), 240)
            app._tick_animation()
            self.assertEqual((app.state, app.frame_index), ("happy", 3))
            app._tick_animation()
            self.assertEqual((app.state, app.frame_index), ("idle", 0))

            # Kuro special idle_5 inverted apex backflip timing
            app.frame_index = 5
            self.assertEqual(app._current_anim_delay(), 115)
        finally:
            app.quit()

    def test_pixel_fx_and_multi_pet_interactions(self) -> None:
        import time
        from PIL import Image
        from pet_platform.window import DesktopPetApp

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        fx_dir = pets_dir / "shared_fx"
        for name in ("taiyaki", "bone", "yuzu", "heart", "sparkle", "wisp"):
            p = fx_dir / f"{name}.png"
            self.assertTrue(p.is_file(), f"Missing pixel FX sprite: {p}")
            with Image.open(p) as im:
                self.assertEqual(im.size, (16, 16))

        app = DesktopPetApp(pets_dir, initial_pet_id="kuro-neko-spirit")
        try:
            app.root.update()
            app.interact_feed()
            self.assertTrue(app._fx_items)
            fx_item = app._fx_items[0]
            self.assertEqual(app.canvas.type(fx_item), "image")
            for step in range(1, 14):
                app._animate_fx(fx_item, step)
            bbox = app.canvas.bbox(fx_item)
            self.assertIsNotNone(bbox)
            self.assertGreaterEqual(bbox[0], 0)
            self.assertGreaterEqual(bbox[1], 0)

            created = app.summon_all_pets(announce=False, save=False)
            self.assertEqual(len(created), 2)
            windows = app.all_pet_windows()
            self.assertEqual(len(windows), 3)
            self.assertEqual(
                {w.current_pet.id for w in windows},
                {"kuro-neko-spirit", "mochi-shiba", "yuzu-capybara"},
            )

            # Place two pets close together on the taskbar and verify pair interaction triggers
            a, b = windows[0], windows[1]
            a._stop_motion("idle")
            b._stop_motion("idle")
            a._pet_cx = 400.0
            b._pet_cx = 460.0
            b._pet_bottom_y = a._pet_bottom_y
            a._last_social_ts = 0.0
            b._last_social_ts = 0.0
            app._check_pet_interactions(time.monotonic())
            self.assertFalse(a.facing_left)
            self.assertTrue(b.facing_left)
            self.assertTrue(a._bubble_visible)

            # Language toggle syncs across all active pet windows
            prev_lang = app.lang
            app.toggle_language()
            for w in app.all_pet_windows():
                self.assertNotEqual(w.lang, prev_lang)
            app.toggle_language()  # restore original settings.json language

            app.dismiss_companions(save=False)
            self.assertEqual(len(app.all_pet_windows()), 1)
        finally:
            app.quit()

    def test_startup_single_pet_and_remembers_last_picked_pet(self) -> None:
        import json
        import tempfile
        from pet_platform.window import DesktopPetApp

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        with tempfile.TemporaryDirectory() as tmp:
            settings_file = Path(tmp) / "settings.json"
            app = DesktopPetApp(pets_dir, remember_pet=True, settings_path=settings_file)
            try:
                app.summon_all_pets(announce=False)
                self.assertEqual(len(app.all_pet_windows()), 3)
                app.switch_pet("yuzu-capybara")
                saved = json.loads(settings_file.read_text(encoding="utf-8"))
                self.assertEqual(saved["last_pet"], "yuzu-capybara")
            finally:
                app.quit()

            # Simulate next launch: launches ONLY 1 pet and restores last picked ('yuzu-capybara')
            app2 = DesktopPetApp(pets_dir, remember_pet=True, settings_path=settings_file)
            try:
                self.assertEqual(app2.current_pet.id, "yuzu-capybara")
                self.assertEqual(len(app2.all_pet_windows()), 1)
            finally:
                app2.quit()

            # Simulate picking a pet on a companion window while multiple pets are active
            app3 = DesktopPetApp(pets_dir, remember_pet=True, settings_path=settings_file)
            try:
                app3.summon_all_pets(announce=False)
                comp = app3.companions[0]
                comp.switch_pet("mochi-shiba")
                saved3 = json.loads(settings_file.read_text(encoding="utf-8"))
                self.assertEqual(saved3["last_pet"], "mochi-shiba")
            finally:
                app3.quit()

            app4 = DesktopPetApp(pets_dir, remember_pet=True, settings_path=settings_file)
            try:
                self.assertEqual(app4.current_pet.id, "mochi-shiba")
                self.assertEqual(len(app4.all_pet_windows()), 1)
            finally:
                app4.quit()

            # start_pet.bat must not override saved last_pet with --pet
            bat_text = (Path(__file__).resolve().parent.parent / "start_pet.bat").read_text(encoding="utf-8")
            self.assertNotIn("--pet kuro-neko-spirit", bat_text)

    def test_create_desktop_shortcut_in_temp_desktop(self) -> None:
        import sys
        import tempfile
        from pet_platform.shortcut import create_desktop_shortcut

        if sys.platform != "win32":
            self.skipTest("Windows shortcut creation only runs on Windows")

        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        with tempfile.TemporaryDirectory() as tmp:
            lnk_path = create_desktop_shortcut(pets_dir, desktop_dir=Path(tmp))
            self.assertTrue(lnk_path.is_file())
            self.assertEqual(lnk_path.name, "Desktop Pet.lnk")
            self.assertGreater(lnk_path.stat().st_size, 100)


if __name__ == "__main__":
    unittest.main()
