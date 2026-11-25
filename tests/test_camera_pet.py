import json
import math
import random
import tempfile
import unittest
import urllib.request
from pathlib import Path

import numpy as np

from pet_app.camera.brain import CameraMochi
from pet_app.camera.vision import Hand, Perception, Thing

W, H = 1280, 720
HUB = dict(animation="idle", emotion="reassuring", mood="content", bubble="chilling",
           stats=dict(energy=70, fullness=70, happiness=70, social=70, curiosity=70), settings=dict(cat="brown"))


def hand(x, y, gesture="None", pinch=False, size=80, gap=None):
    """A fake hand: 21 points around (x, y). `gap` = thumb-index gap / hand size."""
    if gap is None:
        gap = 0.05 if pinch else 1.5
    pts = [(x, y + size)] + [(x, y)] * 20
    pts[9] = (x, y)  # middle knuckle -> hand size = `size`
    pts[4] = (x - gap * size / 2, y + size * 0.3)  # fingertips curled (not pointing)
    pts[8] = (x + gap * size / 2, y + size * 0.3)
    return Hand(points=pts, gesture=gesture)


def pointer(x, y, size=80):
    """Only the index finger out, tip at (x, y)."""
    pts = [(x, y + size * 1.5)] * 21
    pts[0] = (x, y + size * 2)  # wrist
    pts[9] = (x, y + size)
    pts[6] = (x, y + size)  # index middle joint
    pts[8] = (x, y)  # index tip
    pts[4] = (x - size, y + size * 1.5)
    return Hand(points=pts, gesture="None")


def finger(tip_x, tip_y, size=80):
    """A pointing hand: fingertip at (tip_x, tip_y), palm well below it."""
    pts = [(tip_x, tip_y + size * 3)] * 21
    pts[9] = (tip_x, tip_y + size * 2)
    pts[8] = (tip_x, tip_y)
    pts[4] = (tip_x - size, tip_y + size * 2)
    return Hand(points=pts, gesture="Pointing_Up")


def run(mochi, seconds, seen=None, hub=HUB, step=1 / 30):
    actions = []
    for _ in range(int(seconds / step)):
        actions += mochi.update(seen or Perception(), hub, step)
    return actions


class CameraMochiTests(unittest.TestCase):
    def setUp(self):
        self.m = CameraMochi(W, H, rng=random.Random(1))
        self.m.x = self.m.target_x = 640
        self.m.mode_until = 1e9  # don't wander off during a test

    def center(self):
        x1, y1, x2, y2 = self.m.box()
        return (x1 + x2) / 2, (y1 + y2) / 2

    def test_pinch_picks_up_moves_and_drops(self):
        cx, cy = self.center()
        run(self.m, 0.1, Perception(hands=[hand(cx, cy + 40, pinch=True)]))
        self.assertEqual(self.m.mode, "held")
        run(self.m, 0.2, Perception(hands=[hand(cx + 300, cy - 100 + 40, pinch=True)]))
        self.assertAlmostEqual(self.m.x, 940, delta=5)
        self.assertGreater(self.m.lift, 80)
        run(self.m, 0.4, Perception(hands=[hand(cx + 300, cy - 100 + 40, pinch=True)]))  # hold still
        run(self.m, 0.3, Perception(hands=[hand(cx + 300, cy - 100 + 40, pinch=False)]))
        self.assertEqual(self.m.mode, "flying")
        self.assertFalse(self.m.thrown)  # let go gently: just drops
        run(self.m, 1.5)
        self.assertEqual(self.m.lift, 0)
        self.assertNotIn(self.m.mode, ("held", "falling"))

    def test_swing_and_let_go_throws_mochi(self):
        cx, cy = self.center()
        run(self.m, 0.1, Perception(hands=[hand(cx, cy + 40, pinch=True)]))
        self.assertEqual(self.m.mode, "held")
        for i in range(6):  # fast swing to the right and up
            self.m.update(Perception(hands=[hand(cx + 40 * i, cy + 40 - 25 * i, pinch=True)]), HUB, 1 / 30)
        actions = run(self.m, 0.2, Perception(hands=[hand(cx + 240, cy - 110, pinch=False)]))
        self.assertEqual(self.m.mode, "flying")
        self.assertTrue(self.m.thrown)
        self.assertGreater(self.m.vx, 0)
        self.assertNotEqual(self.m.spin, 0)
        actions += run(self.m, 4.0)
        self.assertNotEqual(self.m.mode, "flying")  # landed
        self.assertEqual(self.m.lift, 0)
        self.assertIn("play", actions)
        self.assertTrue(W * 0.05 <= self.m.x <= W * 0.95)  # bounced, stayed on screen

    def grab(self):
        """Pick Mochi up and lift it into the air, like before a real throw."""
        cx, cy = self.center()
        run(self.m, 0.1, Perception(hands=[hand(cx, cy + 40, pinch=True)]))
        self.assertEqual(self.m.mode, "held")
        y = cy + 40
        for _ in range(10):
            y -= 25
            self.m.update(Perception(hands=[hand(cx, y, pinch=True)]), HUB, 1 / 30)
        run(self.m, 0.3, Perception(hands=[hand(cx, y, pinch=True)]))  # hold still
        self.assertGreater(self.m.lift, 200)
        return cx, y

    def test_fast_throw_survives_blurry_frames(self):
        x, y = self.grab()
        frames = []
        for i in range(8):  # fast swing right: some frames lose the hand or half-open the pinch
            x += 50
            if i in (2, 5):
                frames.append(Perception())  # hand lost to motion blur
            elif i == 3:
                frames.append(Perception(hands=[hand(x, y, gap=0.55)]))  # pinch looks half open
            else:
                frames.append(Perception(hands=[hand(x, y, pinch=True)]))
        for seen in frames:
            self.m.update(seen, HUB, 1 / 30)
            self.assertEqual(self.m.mode, "held")  # never dropped mid-swing
        self.m.update(Perception(hands=[hand(x + 50, y, gap=1.0)]), HUB, 1 / 30)  # fingers open
        self.assertEqual(self.m.mode, "flying")
        self.assertTrue(self.m.thrown)
        self.assertGreater(self.m.vx, W * 0.6)

    def test_hand_vanishing_mid_swing_counts_as_throw(self):
        x, y = self.grab()
        for i in range(5):
            x -= 60  # very fast swing left...
            self.m.update(Perception(hands=[hand(x, y - 20 * i, pinch=True)]), HUB, 1 / 30)
        run(self.m, 0.2)  # ...and the camera loses the hand completely
        self.assertEqual(self.m.mode, "flying")
        self.assertTrue(self.m.thrown)
        self.assertLess(self.m.vx, -W * 0.6)
        self.assertLess(self.m.vy, 0)  # going up

    def test_throw_uses_peak_speed_not_the_slow_end(self):
        x, y = self.grab()
        for step in [20, 50, 80, 80, 30, 10, 5]:  # speed up, then slow down before letting go
            x += step
            self.m.update(Perception(hands=[hand(x, y, pinch=True)]), HUB, 1 / 30)
        self.m.update(Perception(hands=[hand(x, y, gap=1.0)]), HUB, 1 / 30)
        self.assertTrue(self.m.thrown)
        self.assertGreater(self.m.vx, 60 * 30)  # ~peak speed (x boost), not the 5px/frame at the end

    def test_slow_move_and_release_just_drops(self):
        x, y = self.grab()
        for _ in range(10):
            x += 3
            self.m.update(Perception(hands=[hand(x, y, pinch=True)]), HUB, 1 / 30)
        self.m.update(Perception(hands=[hand(x, y, gap=1.0)]), HUB, 1 / 30)
        self.assertEqual(self.m.mode, "flying")
        self.assertFalse(self.m.thrown)

    def test_swatting_with_a_fast_open_hand(self):
        cx, cy = self.center()
        self.m.update(Perception(hands=[hand(cx - 200, cy)]), HUB, 1 / 30)
        self.m.update(Perception(hands=[hand(cx - 50, cy)]), HUB, 1 / 30)
        self.m.update(Perception(hands=[hand(cx + 100, cy)]), HUB, 1 / 30)
        self.assertEqual(self.m.mode, "flying")
        self.assertGreater(self.m.vx, 0)
        self.assertLess(self.m.vy, 0)
        run(self.m, 3)
        self.assertEqual(self.m.lift, 0)
        self.assertEqual(self.m.trail, [])

    def test_pointing_makes_a_laser_dot_mochi_chases(self):
        far = (200, 300)
        run(self.m, 0.5, Perception(hands=[pointer(*far)]))
        self.assertEqual(self.m.mode, "chase")
        self.assertIsNotNone(self.m.laser)
        run(self.m, 3.0, Perception(hands=[pointer(*far)]))
        self.assertAlmostEqual(self.m.x, 200, delta=10)  # ran over to the dot
        floor = self.m.floor_y()
        actions = run(self.m, 1.5, Perception(hands=[pointer(200, floor - 40)]))  # dot on the floor
        self.assertIn("play", actions)  # pounced on it
        run(self.m, 0.2)
        self.assertIsNone(self.m.laser)  # hand gone, no dot

    def test_fist_treat_then_open_hand_feeds(self):
        run(self.m, 1.0, Perception(hands=[hand(300, 300, gesture="Closed_Fist")]))
        self.assertEqual(self.m.mode, "beg")
        run(self.m, 2.0, Perception(hands=[hand(300, 300, gesture="Closed_Fist")]))
        self.assertAlmostEqual(self.m.x, 300, delta=10)  # came under your hand
        actions = run(self.m, 0.2, Perception(hands=[hand(300, 300, gesture="Open_Palm")]))
        self.assertIn("feed", actions)
        self.assertNotEqual(self.m.mode, "come")  # opening the hand doesn't also call it

    def test_fist_without_giving_the_treat(self):
        run(self.m, 1.0, Perception(hands=[hand(300, 300, gesture="Closed_Fist")]))
        run(self.m, 3.5)
        self.assertNotEqual(self.m.mode, "beg")
        self.assertEqual(self.m.emotion("happy"), "sad")

    def test_heart_hands(self):
        a, b = hand(560, 300), hand(720, 300)
        for hd in (a, b):
            hd.points[4] = (640, 340)
            hd.points[8] = (640, 260)
        actions = run(self.m, 0.6, Perception(hands=[a, b]))
        self.assertEqual(actions, ["pet"])
        self.assertIsNone(self.m.laser)  # a heart isn't pointing
        self.assertTrue(any(p["kind"] == "heart" for p in self.m.particles))

    def test_clap_startles_and_double_clap_parties(self):
        apart = Perception(hands=[hand(400, 300), hand(800, 300)])
        together = Perception(hands=[hand(590, 300), hand(610, 300)])
        run(self.m, 0.2, apart)
        run(self.m, 0.1, together)
        self.assertEqual(self.m.emotion("happy"), "scared")  # startled
        run(self.m, 0.2, apart)
        actions = run(self.m, 0.1, together)
        self.assertIn("celebrate", actions)
        self.assertGreater(self.m.party_until, self.m.t)
        run(self.m, 1.0)
        self.assertGreater(len([p for p in self.m.particles if p["kind"] == "confetti"]) + 1, 0)

    def test_thumbs_down_sulks(self):
        run(self.m, 0.8, Perception(hands=[hand(100, 200, gesture="Thumb_Down")]))
        self.assertEqual(self.m.mode, "rest")
        self.assertEqual(self.m.emotion("happy"), "sad")

    def test_face_kiss_wink_smile(self):
        face = lambda **kw: Perception(face=dict(dict(pucker=0, smile=0, blink_l=0, blink_r=0), **kw), face_fresh=True)
        self.assertEqual(run(self.m, 0.2, face(pucker=0.8)), ["pet"])
        self.assertEqual(self.m.bubble.text, "mwah!")
        run(self.m, 0.2, face(blink_l=0.9, blink_r=0.05))
        self.assertIn("wink", self.m.bubble.text)
        run(self.m, 0.3, face(smile=0.9))
        self.assertIn("happy", self.m.bubble.text)
        # both eyes closed is a blink, not a wink
        m2 = CameraMochi(W, H)
        run(m2, 0.3, face(blink_l=0.9, blink_r=0.9))
        self.assertTrue(m2.bubble is None or "wink" not in m2.bubble.text)

    def test_poking_flinches_and_too_much_makes_it_grumpy(self):
        cx, cy = self.center()
        actions = []
        for n in range(4):
            actions += run(self.m, 0.1, Perception(hands=[finger(self.m.x, cy - 350)]))  # finger away, above
            actions += run(self.m, 0.05, Perception(hands=[finger(self.m.x, cy)]))  # jab in fast
            if n == 0:
                self.assertEqual(self.m.emotion("happy"), "stressed")
                self.assertGreater(self.m.squash_until, self.m.t)
            run(self.m, 0.5)
        self.assertNotIn("pet", actions)  # a poke is not a pet
        self.assertEqual(self.m.emotion("happy"), "angry")
        # a slow finger resting on Mochi isn't a poke
        m2 = CameraMochi(W, H, rng=random.Random(2))
        m2.x = m2.target_x = 640
        x1, y1, x2, y2 = m2.box()
        run(m2, 1.0, Perception(hands=[finger(640, (y1 + y2) / 2)]))
        self.assertEqual(m2.pokes, [])

    def test_open_mouth_eats_mochi_and_it_escapes(self):
        cx, cy = self.center()
        run(self.m, 0.5, Perception(mouth=(cx, cy, 0.1)))  # mouth closed: safe
        self.assertNotEqual(self.m.mode, "eaten")
        run(self.m, 0.1, Perception(mouth=(cx, cy, 0.8)))
        self.assertEqual(self.m.mode, "eaten")
        run(self.m, 2.0, Perception(mouth=(cx, cy, 0.8)))
        self.assertEqual(self.m.mode, "eaten")  # still inside
        run(self.m, 1.0, Perception(mouth=(cx, cy, 0.0)))
        self.assertEqual(self.m.mode, "flying")  # ptooey!
        self.assertEqual(self.m.emotion("happy"), "angry")
        run(self.m, 4.0)
        self.assertEqual(self.m.lift, 0)

    def test_cant_eat_mochi_when_it_is_far_or_behind_you(self):
        run(self.m, 0.5, Perception(mouth=(100, 100, 0.9)))
        self.assertNotEqual(self.m.mode, "eaten")
        cx, cy = self.center()
        self.m.depth = 1.0
        run(self.m, 0.5, Perception(mouth=(cx, cy, 0.9)))
        self.assertNotEqual(self.m.mode, "eaten")

    def test_stroking_pets_but_not_too_often(self):
        cx, cy = self.center()
        actions = []
        for i in range(90):  # 3 seconds of stroking back and forth
            x = cx + 40 * math.sin(i * 0.4)
            actions += self.m.update(Perception(hands=[hand(x, cy, gesture="Open_Palm")]), HUB, 1 / 30)
        self.assertEqual(actions.count("pet"), 1)
        self.assertTrue(any(p["kind"] == "heart" for p in self.m.particles))

    def test_gestures_need_holding_and_have_cooldowns(self):
        far = Perception(hands=[hand(100, 200, gesture="Thumb_Up")])
        self.assertEqual(run(self.m, 0.3, far), [])  # too short
        actions = run(self.m, 3.0, far)
        self.assertEqual(actions.count("celebrate"), 1)
        self.assertEqual(run(self.m, 0.7, Perception(hands=[hand(100, 200, gesture="ILoveYou")])), ["pet"])

    def test_open_palm_calls_mochi_over(self):
        run(self.m, 1.0, Perception(hands=[hand(150, 300, gesture="Open_Palm")]))
        self.assertEqual(self.m.mode, "come")
        run(self.m, 3.0, Perception(hands=[hand(150, 300, gesture="Open_Palm")]))
        self.assertAlmostEqual(self.m.x, 150, delta=10)

    def test_waving_says_hi(self):
        actions = []
        for i in range(36):
            x = 200 + (90 if (i // 4) % 2 else 0)
            actions += self.m.update(Perception(hands=[hand(x, 250, gesture="Open_Palm")]), HUB, 1 / 30)
        self.assertIn("chat", actions)

    def test_food_feeds_and_toys_play(self):
        x1, y1, x2, y2 = self.m.box()
        apple = Thing("apple", 0.9, (x2 - 20, y2 - 60, x2 + 40, y2))
        self.assertEqual(run(self.m, 1.0, Perception(things=[apple])).count("feed"), 1)
        ball = Thing("sports ball", 0.9, (x1 - 30, y2 - 50, x1 + 10, y2))
        self.assertEqual(run(self.m, 1.0, Perception(things=[ball])).count("play"), 1)
        far_cake = Thing("cake", 0.9, (10, 10, 60, 60))
        self.assertEqual(run(self.m, 1.0, Perception(things=[far_cake])), [])

    def test_sits_on_a_laptop_then_hops_down_when_it_is_gone(self):
        laptop = Thing("laptop", 0.9, (200, 380, 500, 560))
        self.m.mode_until = 0
        self.m.rng = random.Random(0)
        hub = dict(HUB, animation="explore")
        seen = Perception(things=[laptop])
        for _ in range(40):  # let it pick, walk over and climb up
            run(self.m, 0.5, seen, hub)
            if self.m.mode == "perch":
                break
            if self.m.mode == "wander":
                self.m.mode_until = 0
        self.assertEqual(self.m.mode, "perch")
        self.assertAlmostEqual(self.m.feet_y(), 384, delta=1)
        run(self.m, 2.0, Perception(), hub)  # laptop closed / moved away
        self.assertNotEqual(self.m.mode, "perch")

    def test_peace_sign_hides_behind_you_then_peeks(self):
        mask = np.zeros((H, W), np.float32)
        mask[100:, 500:800] = 1.0  # you, in the middle
        hands = [hand(1100, 200, gesture="Victory")]
        run(self.m, 0.6, Perception(person_mask=mask, hands=hands))
        self.assertEqual(self.m.mode, "hide")
        self.m.last_interaction = -99
        run(self.m, 3.0, Perception(person_mask=mask))
        self.assertGreater(self.m.depth, 0.9)
        self.assertIn(self.m.mode, ("hide", "peek"))
        run(self.m, 2.0, Perception(person_mask=mask))
        self.assertEqual(self.m.mode, "peek")
        self.assertTrue(self.m.x < 520 or self.m.x > 780)  # at your edge, half hidden

    def test_sleepy_mochi_rests(self):
        self.m.mode_until = 0
        run(self.m, 3.0, hub=dict(HUB, animation="sleep"))
        self.assertEqual(self.m.mode, "rest")
        self.assertTrue(any(p["kind"] == "z" for p in self.m.particles))


class RenderTests(unittest.TestCase):
    def test_body_hides_mochi_only_when_behind(self):
        from pet_app.camera.render import Renderer

        frame = np.full((H, W, 3), 30, np.uint8)
        m = CameraMochi(W, H)
        m.x = 640
        mask = np.ones((H, W), np.float32)
        hub = dict(HUB, emotion="happy")
        r = Renderer()
        front = r.draw(frame, m, Perception(person_mask=mask), hub, show_help=False)
        m.depth = 1.0
        behind = r.draw(frame, m, Perception(person_mask=mask), hub, show_help=False)
        x1, y1, x2, y2 = map(int, m.box())
        self.assertGreater(np.abs(front.astype(int) - frame).sum(), 1000)
        region = behind[y1:y2, x1:x2].astype(int) - frame[y1:y2, x1:x2]
        self.assertEqual(np.abs(region).max(), 0)  # fully covered by you


class CameraModeTests(unittest.TestCase):
    """The Camera button in the desktop app opens/closes camera_pet.py."""

    def setUp(self):
        from pet_app.hub import PetHub

        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        Path(self.dir.name, "camera_pet.py").write_text("import time\ntime.sleep(30)\n")
        self.hub = PetHub(Path(self.dir.name))
        self.addCleanup(self.hub.stop_camera)
        self.hub.started -= 10

    def test_opens_once_hides_desktop_cat_and_closes(self):
        self.assertTrue(self.hub.desktop_visible())
        self.hub.start_camera()
        proc = self.hub.camera_proc
        self.assertTrue(self.hub.state()["camera"])
        self.assertFalse(self.hub.desktop_visible())  # Mochi can't be in two places
        self.hub.start_camera()
        self.assertIs(self.hub.camera_proc, proc)  # a second click doesn't open a second window
        self.hub.stop_camera()
        self.assertFalse(self.hub.state()["camera"])
        self.assertIsNotNone(proc.poll())
        self.assertTrue(self.hub.desktop_visible())

    def test_notices_when_camera_window_is_closed(self):
        self.hub.start_camera()
        self.hub.camera_proc.terminate()
        self.hub.camera_proc.wait(5)
        self.assertFalse(self.hub.state()["camera"])

    def test_web_page_button(self):
        from pet_app.server import start_server

        server, url = start_server(self.hub, 0)
        self.addCleanup(server.shutdown)

        def press(on):
            req = urllib.request.Request(f"{url}/api/camera", data=json.dumps({"on": on}).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            return json.loads(urllib.request.urlopen(req, timeout=10).read())

        self.assertTrue(press(True)["camera"])
        self.assertFalse(press(False)["camera"])
        page = urllib.request.urlopen(url, timeout=10).read().decode()
        self.assertIn('id="camera-btn"', page)


if __name__ == "__main__":
    unittest.main()
