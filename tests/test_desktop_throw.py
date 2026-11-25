"""Throwing desktop Mochi: flinging, bouncing off the screen edges and landing (no window needed)."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pet_app import desktop_common
from pet_app.desktop_common import DesktopBehaviour
from pet_app.hub import PetHub


class FakePet(DesktopBehaviour):
    """The shared desktop logic with a pretend screen instead of a real window."""

    def __init__(self, hub):
        self.hub = hub
        self.state = hub.state()
        self.width, self.bubble_h, self.sprite_h = 240, 100, 90
        self.height = self.bubble_h + self.sprite_h + 24
        self.screen_w, self.screen_h = 1920, 1080
        self.x, self.y = 800.0, 500.0
        self.init_motion()
        self.shown = True
        self.positions = []

    def call_later(self, ms, cb): pass
    def resize_for_size(self): pass
    def load_image(self, emotion, facing): return emotion
    def draw_sprite(self, image, bob): self.drawn = image
    def draw_bubble(self, text): pass
    def measure_text(self, text): return len(text) * 7
    def position_window(self, x, y): self.positions.append((x, y))
    def show_window(self): pass
    def hide_window(self): pass
    def pointer_xy(self): return (0, 0)


class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


class ThrowTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        hub = PetHub(Path(self.dir.name))
        hub.update_settings({"desktop": "always", "behaviour": "sit"})
        self.pet = FakePet(hub)
        self.clock = Clock()
        patcher = mock.patch.object(desktop_common.time, "monotonic", self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def swipe(self, dx_per_step, dy_per_step, steps=6, step_s=0.016):
        p = self.pet
        x, y = 900, 600
        p.on_press(SimpleNamespace(x_root=x, y_root=y))
        for _ in range(steps):
            self.clock.t += step_s
            x, y = x + dx_per_step, y + dy_per_step
            p.on_drag(SimpleNamespace(x_root=x, y_root=y))
        self.clock.t += step_s
        p.on_release(SimpleNamespace(x_root=x + dx_per_step, y_root=y + dy_per_step))

    def run_ticks(self, n):
        for _ in range(n):
            self.pet.tick()
            if self.pet.fly is None:
                break

    def test_fast_swipe_throws_and_it_lands_on_the_floor(self):
        self.swipe(40, -10)
        self.assertIsNotNone(self.pet.fly)
        self.assertGreater(self.pet.fly[0], 20)  # flying right, fast
        self.run_ticks(600)
        self.assertIsNone(self.pet.fly)  # it came to rest
        self.assertAlmostEqual(self.pet.y, self.pet.floor_y(), delta=1)

    def test_bounces_off_the_side_of_the_screen(self):
        self.pet.x = 1500
        self.swipe(60, 0)
        xs = []
        for _ in range(80):
            self.pet.tick()
            xs.append(self.pet.x)
        right_wall = self.pet.screen_w - self.pet.width / 2 - max(30, self.pet.sprite_h * 0.45)
        self.assertLessEqual(max(xs), right_wall + 0.01)  # never goes through the edge
        self.assertLess(xs[-1], max(xs) - 50)           # and came back the other way

    def test_slow_drag_is_a_gentle_drop(self):
        self.swipe(2, 1, steps=4, step_s=0.05)
        self.assertIsNone(self.pet.fly)
        before = (self.pet.x, self.pet.y)
        self.pet.tick()
        self.assertEqual((self.pet.x, self.pet.y), before)  # stays where you put it

    def test_stopping_before_letting_go_is_a_drop(self):
        p = self.pet
        p.on_press(SimpleNamespace(x_root=900, y_root=600))
        for i in range(5):
            self.clock.t += 0.016
            p.on_drag(SimpleNamespace(x_root=900 + 40 * (i + 1), y_root=600))
        self.clock.t += 0.4  # hold still, then let go
        p.on_release(SimpleNamespace(x_root=1100, y_root=600))
        self.assertIsNone(p.fly)

    def test_catch_it_mid_air(self):
        self.swipe(40, -20)
        self.pet.tick()
        self.pet.on_press(SimpleNamespace(x_root=1000, y_root=500))
        self.assertIsNone(self.pet.fly)

    def test_too_many_throws_make_it_grumpy(self):
        for _ in range(6):
            self.swipe(40, -10)
            self.run_ticks(600)
        self.assertEqual(self.pet.face[0], "angry")

    def test_a_throw_counts_as_play(self):
        with mock.patch.object(self.pet.hub, "act", wraps=self.pet.hub.act) as act:
            self.swipe(40, -10)
            self.run_ticks(600)
            act.assert_called_with("play")

    def test_looks_scared_while_flying(self):
        self.swipe(40, -10)
        self.pet.tick()
        self.assertEqual(self.pet.drawn, "scared")


if __name__ == "__main__":
    unittest.main()
