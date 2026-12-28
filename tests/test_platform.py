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

            # Once triggered, idle_2 must step smoothly through 2 -> 3 -> 4 -> 5 -> 0
            app.frame_index = 2
            seq = [app.frame_index]
            delays = [app._current_anim_delay()]
            for _ in range(4):
                app._advance_idle_frame()
                seq.append(app.frame_index)
                delays.append(app._current_anim_delay())
            self.assertEqual(seq, [2, 3, 4, 5, 0])
            self.assertEqual(delays[:4], [140, 140, 750, 140])
        finally:
            app.quit()

    def test_8_frame_walk_and_115ms_delay(self) -> None:
        from pet_platform.models import _sprite_sort_key
        from pet_platform.window import DesktopPetApp

        self.assertLess(_sprite_sort_key(Path("walk_2.png")), _sprite_sort_key(Path("walk_10.png")))
        pets_dir = Path(__file__).resolve().parent.parent / "pets"
        pets, errors = discover_pets(pets_dir)
        self.assertEqual(errors, [])
        for p in pets:
            self.assertEqual(len(p.sprites["idle"]), 6)
            self.assertEqual(len(p.sprites["walk"]), 8)
            self.assertEqual(len(p.sprites["fall"]), 2)
            self.assertEqual(len(p.sprites["land"]), 2)
            self.assertEqual(len(p.sprites["pet"]), 2)
            self.assertEqual(len(p.sprites["feed"]), 2)
            self.assertEqual([f.name for f in p.sprites["walk"]], [f"walk_{i}.png" for i in range(8)])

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
            # Showing and hiding a bubble while stopped must NOT shift the pet anchor.
            app.show_bubble("Testing stationary spot")
            app.root.update()
            app._hide_bubble()
            app.root.update()
            self.assertEqual((app._pet_cx, app._pet_bottom_y), (cx0, by0))

            # Walking moves across the desktop; stopping zeroes velocity and holds spot.
            app._start_walk()
            for _ in range(5):
                app._tick_motion()
            self.assertGreater(abs(app._pet_cx - cx0), 3.0)
            self.assertEqual(app._pet_bottom_y, by0)

            app._stop_motion("idle")
            sx, sy = app._pet_cx, app._pet_bottom_y
            self.assertEqual((app.vx, app.vy), (0.0, 0.0))
            for _ in range(5):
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
            for _ in range(5):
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

            app._dragging = True
            app._on_release(None)  # type: ignore[arg-type]
            self.assertEqual(app.state, "sleep")

            # 2) Clicking the pet wakes it up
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
            for _ in range(5):
                app._tick_motion()
            self.assertGreater(abs(app._pet_cx - cx_drop), 3.0)

            # Dragging while asleep keeps pet asleep and resets _dragging
            app.start_sleep()
            app._on_drag(SimpleNamespace(x_root=600, y_root=450))  # type: ignore[arg-type]
            app._on_release(None)  # type: ignore[arg-type]
            self.assertFalse(app._dragging)
            self.assertEqual(app.state, "sleep")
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
            self.assertEqual(app.state, "fall")

            app._on_release(None)  # type: ignore[arg-type]
            self.assertEqual(app.state, "fall")

            # Fall until touchdown on the black taskbar
            for _ in range(80):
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
            self.assertEqual(app._current_anim_delay(), 260)
        finally:
            app.quit()


if __name__ == "__main__":
    unittest.main()
