"""Camera Mochi's behaviour: walking around you, hiding behind you, visiting
objects, and reacting to your hands. Pure logic (numpy only) so it can be
tested without a camera. `update()` returns hub actions such as "pet".
"""

import math
import random
from dataclasses import dataclass

import numpy as np

FOOD = {"banana", "apple", "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "cup", "bowl", "bottle", "wine glass"}
TOYS = {"sports ball", "teddy bear", "frisbee", "mouse", "remote", "kite"}
PERCH = {"laptop", "book", "keyboard", "tv", "chair", "couch", "bed", "dining table", "bench", "suitcase", "backpack", "toilet"}
# Hand shapes MediaPipe names itself; anything else with one finger out is "pointing".
NAMED_SHAPES = {"Open_Palm", "Closed_Fist", "Thumb_Up", "Thumb_Down", "Victory", "ILoveYou"}
CHASE_LINES = ["a red dot!!", "must... catch...", "the DOT!", "mine mine mine!"]

RELEASE_RATIO = 0.75  # pinch opened this wide = let go
THROW_SPEED = 0.35  # hand speed (screen widths per second) that counts as a throw
THROW_BOOST = 1.3  # throws feel better a bit stronger than the hand

COMMENTS = {
    "cell phone": "scrolling again?",
    "laptop": "ooh, warm laptop!",
    "book": "reading? nerd lah",
    "cup": "what's in the cup?",
    "bottle": "drink water ah",
    "mouse": "a MOUSE?!",
    "keyboard": "can I type?",
    "tv": "what we watching?",
    "chair": "comfy chair...",
    "teddy bear": "new friend!",
}


@dataclass
class Bubble:
    text: str
    until: float


class CameraMochi:
    def __init__(self, width, height, rng=None):
        self.w, self.h = width, height
        self.rng = rng or random.Random()
        self.x = width * 0.7
        self.depth = 0.0  # 0 = in front of you, 1 = behind you
        self.target_x = self.x
        self.target_depth = 0.0
        self.lift = 0.0  # pixels above the floor (jumping, held, falling)
        self.vy = 0.0
        self.jump_t = None
        self.facing = 1
        self.mode = "wander"  # wander, rest, come, held, falling, perch, visit, hide, peek
        self.mode_until = 0.0
        self.perch_box = None
        self.perch_label = None
        self.perch_seen = 0.0
        self.hold_hand_lost = 0.0
        self.grab_offset = (0.0, 0.0)
        self.bubble = None
        self.reaction = None  # (emotion, until)
        self.particles = []  # dicts: kind, x, y, vx, vy, life
        self.cooldowns = {}
        self.gesture_since = {}
        self.palm_history = []
        self.prev_palms = []
        self.commented = {}
        self.last_interaction = -99.0
        self.t = 0.0
        self.recent_gesture = "None"
        self.walk_bob = 0.0
        self.visit_perch = False
        self.target_box = None
        self.vx = 0.0  # sideways speed while flying (px/s)
        self.angle = 0.0  # spin while thrown (degrees)
        self.spin = 0.0
        self.thrown = False
        self.bounces = 0
        self.hold_track = []  # recent pinch positions, to work out the throw
        self.hold_point = None
        self.hold_missing = 0.0  # seconds the holding hand hasn't been seen
        self.hand_prev = {}  # hand index -> (palm, t) for hand speed
        self.trail = []  # recent positions while thrown, for the motion trail
        self.laser = None  # fingertip position while you point (red dot)
        self.pointing_since = None
        self.fist_since = None
        self.last_fist = None  # (palm, time) of the pretend-treat fist
        self.heart_since = None
        self.palm_gaps = []  # (time, distance between your palms) for claps
        self.claps = []
        self.party_until = 0.0
        self.face_counts = {}
        self.prev_tips = {}
        self.pokes = []
        self.squash_until = 0.0
        self.eaten_at = None
        self.mouth_pos = None

    # ---------- geometry ----------
    def floor_y(self, depth=None):
        d = self.depth if depth is None else depth
        return self.h * (0.97 - 0.17 * d)

    def scale(self):
        return 1.0 - 0.4 * self.depth

    def height_px(self):
        return self.h * 0.30 * self.scale()

    def feet_y(self):
        if self.mode == "perch" and self.perch_box:
            return self.perch_box[1] + 4
        return self.floor_y() - self.lift

    def box(self, pad=0.0):
        hgt = self.height_px()
        wid = hgt * 0.85
        fy = self.feet_y()
        return (self.x - wid / 2 - pad * wid, fy - hgt - pad * hgt, self.x + wid / 2 + pad * wid, fy + pad * hgt)

    def contains(self, point, pad=0.15):
        x1, y1, x2, y2 = self.box(pad)
        return x1 <= point[0] <= x2 and y1 <= point[1] <= y2

    # ---------- helpers ----------
    def ready(self, key, seconds):
        if self.t - self.cooldowns.get(key, -1e9) >= seconds:
            self.cooldowns[key] = self.t
            return True
        return False

    def say(self, text, seconds=3.0, force=False):
        if force or not self.bubble or self.bubble.until < self.t:
            self.bubble = Bubble(text, self.t + seconds)

    def react(self, emotion, seconds=3.0):
        self.reaction = (emotion, self.t + seconds)

    def burst(self, kind, n=8):
        x1, y1, x2, y2 = self.box()
        for _ in range(n):
            self.particles.append(dict(kind=kind, x=self.rng.uniform(x1, x2), y=self.rng.uniform(y1, y1 + (y2 - y1) * 0.4),
                                       vx=self.rng.uniform(-60, 60), vy=self.rng.uniform(-160, -60), life=1.4))

    def jump(self):
        if self.mode not in ("held", "flying", "perch", "eaten"):
            self.jump_t = self.t

    def emotion(self, hub_emotion):
        if self.reaction and self.reaction[1] > self.t:
            return self.reaction[0]
        if self.mode == "held" or (self.mode == "flying" and self.thrown):
            return "scared"
        return hub_emotion

    @staticmethod
    def person_box(mask):
        if mask is None:
            return None
        small = mask[::8, ::8] > 0.5
        if small.mean() < 0.02:
            return None
        ys, xs = np.nonzero(small)
        return (xs.min() * 8, ys.min() * 8, xs.max() * 8, ys.max() * 8, float(xs.mean() * 8))

    # ---------- main update ----------
    def update(self, seen, hub_state, dt):
        """Advance one frame. Returns a list of hub actions to apply."""
        self.t += dt
        actions = []
        person = self.person_box(seen.person_mask)
        if self.mode == "eaten":
            self.while_eaten(seen.mouth)
        else:
            self.handle_extras(seen.hands, seen.face, seen.face_fresh, actions)
            self.handle_hands(seen.hands, actions, dt)
            self.handle_mouth(seen.mouth)
            self.handle_things(seen.things, actions)
            if self.mode not in ("held", "flying", "come", "eaten", "chase", "beg") and self.t - self.last_interaction > 4:
                self.autonomous(hub_state, seen.things, person)
        self.move(dt, seen.things, actions)
        self.update_particles(dt)
        return actions

    def handle_hands(self, hands, actions, dt=1 / 30):
        # Picked up: follow the hand until you let go (or swing so fast the
        # camera loses your hand, which also counts as letting go).
        if self.mode == "held":
            holder = self.holding_hand(hands)
            if holder:
                self.hold_missing = 0.0
                px, py = holder.pinch_point
                self.hold_point = (px, py)
                self.x = px + self.grab_offset[0]
                self.lift = max(0.0, self.floor_y() - (py + self.grab_offset[1]))
                self.hold_track = [(t, x, y) for t, x, y in self.hold_track if self.t - t < 0.3] + [(self.t, px, py)]
                self.last_interaction = self.t
                if holder.pinch_ratio > RELEASE_RATIO:  # fingers opened: let go
                    self.release()
            else:
                self.hold_missing += dt
                if self.hold_missing > 0.12:
                    self.release()
            return

        palms = [hd.palm for hd in hands]
        for hd in hands:
            if hd.pinching and self.contains(hd.pinch_point, pad=0.1):
                self.mode = "held"
                self.depth = self.target_depth = 0.0
                self.perch_box = None
                px, py = hd.pinch_point
                self.grab_offset = (self.x - px, self.feet_y() - py)
                self.hold_hand_lost = 0.0
                self.hold_track = [(self.t, px, py)]
                self.hold_point = (px, py)
                self.hold_missing = 0.0
                self.angle = self.spin = 0.0
                self.say("hey! put me down!", 2.5, force=True)
                self.last_interaction = self.t
                return

        # Swat: a fast open hand through Mochi knocks it flying.
        speeds = {}
        for i, hd in enumerate(hands):
            prev = self.hand_prev.get(i)
            if prev and self.t > prev[1]:
                (px, py), pt = prev
                vx, vy = (hd.palm[0] - px) / (self.t - pt), (hd.palm[1] - py) / (self.t - pt)
                speeds[i] = (vx, vy)
                fast = math.hypot(vx, vy) > self.w * 1.1
                # Palm on Mochi, or a sideways swipe right through it between frames.
                # (A fingertip jab with the palm outside is a poke, not a swat.)
                mid = ((hd.palm[0] + px) / 2, (hd.palm[1] + py) / 2)
                through = self.contains(hd.palm, pad=0.15) or (self.contains(mid, pad=0.15) and abs(vx) > abs(vy))
                poking = self.contains(hd.points[8], pad=0.0) and not self.contains(hd.palm, pad=0.1)
                if fast and through and not poking and not hd.pinching and self.depth < 0.5 and self.ready("swat", 1.0):
                    self.launch(vx * 0.8, min(vy * 0.8, -self.h * 0.9), thrown=True)
                    self.react("scared", 2)
                    self.say("WAAAH!", 1.5, force=True)
                    self.last_interaction = self.t
                    self.hand_prev = {k: (h.palm, self.t) for k, h in enumerate(hands)}
                    return
        self.hand_prev = {i: (hd.palm, self.t) for i, hd in enumerate(hands)}

        # Poking: a fingertip jabbing quickly into Mochi (palm outside).
        tips = {}
        for i, hd in enumerate(hands):
            tip = hd.points[8]
            tips[i] = tip
            prev = self.prev_tips.get(i)
            if prev and dt > 0 and self.depth < 0.5:
                speed = math.hypot(tip[0] - prev[0], tip[1] - prev[1]) / dt
                if self.contains(tip, pad=0.0) and not self.contains(hd.palm, pad=0.1) and speed > hd.size * 2.5:
                    self.poke(tip)
        self.prev_tips = tips

        # Petting: a moving hand (palm) over Mochi.
        for i, hd in enumerate(hands):
            vx, vy = speeds.get(i, (0.0, 0.0))
            if math.hypot(vx, vy) > self.w * 0.9:
                continue  # too fast to be a pet
            touching = self.contains(hd.palm, pad=0.25)
            moved = any(math.hypot(hd.palm[0] - p[0], hd.palm[1] - p[1]) > hd.size * 0.12 for p in self.prev_palms)
            if touching and moved and self.depth < 0.5:
                self.last_interaction = self.t
                if self.ready("pet-fx", 0.6):
                    self.burst("heart", 3)
                    self.react("reassuring", 2.5)
                    self.say("purrr...", 2.0)
                if self.ready("pet", 6):
                    actions.append("pet")
        self.prev_palms = palms

        # Gestures need to be held a moment so a flicker doesn't count.
        current = {hd.gesture for hd in hands if hd.gesture not in ("None", "")}
        for g in list(self.gesture_since):
            if g not in current:
                del self.gesture_since[g]
        for g in current:
            self.gesture_since.setdefault(g, self.t)
        held = lambda g, s: g in self.gesture_since and self.t - self.gesture_since[g] >= s
        if current:
            self.recent_gesture = sorted(current)[0]

        if held("Thumb_Up", 0.5) and self.ready("celebrate", 8):
            actions.append("celebrate")
            self.burst("confetti", 24)
            self.jump()
            self.react("happy", 3)
            self.say("yaaay!", 2.5, force=True)
            self.last_interaction = self.t
        if held("ILoveYou", 0.5) and self.ready("love", 8):
            actions.append("pet")
            self.burst("heart", 14)
            self.react("happy", 3)
            self.say("love you too!", 2.5, force=True)
            self.last_interaction = self.t
        if held("Victory", 0.5) and self.ready("hide", 6):
            self.mode = "hide"
            self.mode_until = self.t + 6
            self.say("hide and seek!", 2.5, force=True)
        open_palm = [hd for hd in hands if hd.gesture == "Open_Palm"]
        if open_palm:
            palm = open_palm[0].palm
            self.palm_history = [(t, x) for t, x in self.palm_history if self.t - t < 1.2] + [(self.t, palm[0])]
            if self.is_waving() and self.ready("wave", 10):
                actions.append("chat")
                self.react("happy", 2)
                self.say("hi hi!", 2.5, force=True)
                self.jump()
                self.last_interaction = self.t
            elif (held("Open_Palm", 0.8) and not self.contains(palm) and self.mode != "beg"
                  and self.t - self.cooldowns.get("treat-given", -9) > 1.5):
                if self.mode != "come":
                    self.say("coming!", 1.5, force=True)
                self.mode = "come"
                self.perch_box = None
                self.target_x = palm[0]
                self.target_depth = 0.0
                self.last_interaction = self.t
        else:
            self.palm_history = []
            if self.mode == "come":
                self.mode = "wander"
                self.mode_until = self.t + 2

    # ---------- more gestures ----------
    def handle_extras(self, hands, face, face_fresh, actions):
        names = []
        busy = self.mode in ("held", "flying", "eaten")
        dist = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])

        two = len(hands) >= 2
        if two:
            a, b = hands[0], hands[1]
            size = (a.size + b.size) / 2
            heart = (dist(a.points[4], b.points[4]) < 0.8 * size and dist(a.points[8], b.points[8]) < 0.8 * size
                     and dist(a.palm, b.palm) > 0.6 * size)
        else:
            heart = False

        # Point with one finger: a laser dot Mochi chases.
        pointer = None if heart else next((hd for hd in hands if hd.pointing and hd.gesture not in NAMED_SHAPES), None)
        self.pointing_since = (self.pointing_since or self.t) if pointer else None
        if pointer and self.t - self.pointing_since >= 0.3 and not busy:
            names.append("Pointing (laser)")
            self.laser = pointer.points[8]
            self.chase(actions)
        elif self.laser is not None:
            self.laser = None
            if self.mode == "chase":
                self.mode = "wander"
                self.mode_until = self.t + 1.5
                self.say("where did it go?", 1.5)

        # Closed fist = a pretend treat. Mochi begs; open your hand to give it.
        fist = next((hd for hd in hands if hd.gesture == "Closed_Fist"), None)
        self.fist_since = (self.fist_since or self.t) if fist else None
        if fist:
            self.last_fist = (fist.palm, self.t)
        if fist and self.t - self.fist_since >= 0.6 and not busy:
            names.append("Fist (treat)")
            if self.mode != "beg":
                self.say("treat? treat??", 2.5, force=True)
            self.mode = "beg"
            self.perch_box = None
            self.target_x, self.target_depth = fist.palm[0], 0.0
            self.react("happy", 1)
            self.last_interaction = self.t
        if self.mode == "beg" and not fist:
            opened = next((hd for hd in hands if hd.gesture == "Open_Palm"), None)
            if opened and self.last_fist and self.t - self.last_fist[1] < 3 and abs(opened.palm[0] - self.x) < self.w * 0.2:
                if self.ready("treat", 30):
                    actions.append("feed")
                self.cooldowns["treat-given"] = self.t
                self.burst("crumb", 12)
                self.react("happy", 3)
                self.say("nom nom! *crunch*", 2.5, force=True)
                self.mode, self.mode_until = "wander", self.t + 2
                self.last_interaction = self.t
            elif self.last_fist and self.t - self.last_fist[1] > 3:
                self.mode, self.mode_until = "wander", self.t + 2
                self.react("sad", 2)
                self.say("no treat...?", 2, force=True)

        # Two hands: heart shape, or clapping.
        if two:
            self.heart_since = (self.heart_since or self.t) if heart else None
            if heart and self.t - self.heart_since >= 0.4:
                names.append("Heart hands")
                if self.ready("heart", 10):
                    actions.append("pet")
                    self.burst("heart", 20)
                    self.react("happy", 3)
                    self.say("aww, love you too!", 2.5, force=True)
                    self.jump()
                    self.last_interaction = self.t
            gap = dist(a.palm, b.palm)
            self.palm_gaps = [(t, g) for t, g in self.palm_gaps if self.t - t < 0.4] + [(self.t, gap)]
            if gap < 0.9 * size and max(g for _, g in self.palm_gaps) > 2.0 * size and self.ready("clap", 0.35):
                self.palm_gaps = []
                self.claps = [c for c in self.claps if self.t - c < 1.5] + [self.t]
                names.append("Clap")
                self.last_interaction = self.t
                if len(self.claps) >= 2:
                    self.claps = []
                    self.party_until = self.t + 3
                    self.burst("confetti", 20)
                    self.react("happy", 3)
                    self.say("party time!!", 2.5, force=True)
                    if self.ready("party", 15):
                        actions.append("celebrate")
                elif not busy:
                    self.jump()
                    self.react("scared", 1)
                    self.say("!!", 1, force=True)
        else:
            self.heart_since = None
            self.palm_gaps = []

        # Thumbs down: Mochi sulks.
        down = "Thumb_Down" in self.gesture_since and self.t - self.gesture_since["Thumb_Down"] >= 0.5
        if down and not busy and self.ready("sulk", 8):
            names.append("Thumbs down")
            self.react("sad", 4)
            self.say("hmph... fine.", 2.5, force=True)
            self.mode, self.mode_until = "rest", self.t + 4
            self.target_x, self.target_depth = self.x, self.depth
            self.last_interaction = self.t

        # Your face: kiss, wink, smile (checked a few times a second).
        if face and face_fresh:
            def seen(key, cond):
                self.face_counts[key] = self.face_counts.get(key, 0) + 1 if cond else 0
                return self.face_counts[key]
            bl, br = face["blink_l"], face["blink_r"]
            if seen("kiss", face["pucker"] > 0.55) >= 2 and self.ready("kiss", 12):
                names.append("Kiss")
                actions.append("pet")
                self.burst("heart", 12)
                self.react("happy", 3)
                self.say("mwah!", 2, force=True)
            if seen("wink", (bl > 0.5 and br < 0.25) or (br > 0.5 and bl < 0.25)) >= 2 and self.ready("wink", 6):
                names.append("Wink")
                self.react("happy", 2)
                self.say("*winks back* ;)", 2, force=True)
            if seen("smile", face["smile"] > 0.6) >= 4 and self.ready("smile", 30):
                names.append("Smile")
                self.react("happy", 3)
                self.say("you look happy! hehe", 2.5, force=True)
                self.jump()
        if names:
            self.recent_gesture = names[0]

    def chase(self, actions):
        lx, ly = self.laser
        if self.mode != "chase":
            self.say(self.rng.choice(CHASE_LINES), 2, force=True)
        self.mode = "chase"
        self.perch_box = None
        self.target_x, self.target_depth = lx, 0.0
        self.react("scared", 0.5)  # big hunting eyes
        self.last_interaction = self.t
        low = ly > self.floor_y() - self.height_px() * 1.2
        if low and abs(self.x - lx) < self.height_px() * 0.4 and self.ready("pounce", 1.2):
            self.jump()
            self.say("got it!!", 1.2, force=True)
            if self.ready("laser-play", 20):
                actions.append("play")

    def poke(self, tip):
        if not self.ready("poke", 0.5):
            return
        self.last_interaction = self.t
        self.pokes = [t for t in self.pokes if self.t - t < 6] + [self.t]
        self.squash_until = self.t + 0.25
        away = 1 if tip[0] < self.x else -1
        if len(self.pokes) >= 4:
            self.pokes = []
            self.react("angry", 4)
            self.say("ok that's it! hmph!", 2.5, force=True)
            self.mode = "wander"
            self.target_x = self.w * (0.9 if away > 0 else 0.1)
            self.mode_until = self.t + 4
        else:
            self.react("stressed", 1.2)
            self.say(self.rng.choice(["hey!", "ow!", "stop poking me!", "rude!", "mrrp?!"]), 1.2, force=True)
            self.target_x = min(max(self.x + away * self.w * 0.08, self.w * 0.05), self.w * 0.95)
            self.facing = away
            self.jump()

    def holding_hand(self, hands):
        """The hand still holding Mochi: near where it was, fingers not wide open.
        Looser than the grab check, so a blurry frame doesn't drop Mochi."""
        if not self.hold_point:
            return None
        best, best_d = None, self.w * 0.4  # a fast hand can move far between frames
        for hd in hands:
            d = math.hypot(hd.pinch_point[0] - self.hold_point[0], hd.pinch_point[1] - self.hold_point[1])
            if d < best_d and hd.pinch_ratio < 1.2:
                best, best_d = hd, d
        return best

    def throw_velocity(self):
        """Peak hand speed over the last ~0.2 s (people slow down as they let go)."""
        pts = [p for p in self.hold_track if self.hold_track[-1][0] - p[0] <= 0.2]
        if len(pts) < 2:
            return 0.0, 0.0
        best, best_speed = (0.0, 0.0), 0.0
        for k in range(1, len(pts)):
            # average over 2 steps to smooth out jittery landmarks
            a = pts[max(0, k - 2)]
            b = pts[k]
            dt = b[0] - a[0]
            if dt <= 0:
                continue
            v = ((b[1] - a[1]) / dt, (b[2] - a[2]) / dt)
            sp = math.hypot(*v)
            if sp > best_speed:
                best, best_speed = v, sp
        return best

    def hand_velocity(self):
        return self.throw_velocity()

    def release(self):
        vx, vy = self.throw_velocity()
        self.hold_point = None
        if math.hypot(vx, vy) > self.w * THROW_SPEED:
            self.launch(vx * THROW_BOOST, vy * THROW_BOOST, thrown=True)
            self.say("wheeeee!", 1.5, force=True)
        else:
            self.launch(0.0, 0.0)
            self.say("whoa!", 1.2, force=True)

    def launch(self, vx, vy, thrown=False):
        """Start flying: vy is screen speed (positive = down)."""
        self.mode = "flying"
        self.vx = max(-self.w * 2.5, min(self.w * 2.5, vx))
        self.vy = max(-self.h * 3.0, min(self.h * 3.0, vy))
        self.thrown = thrown
        self.bounces = 0
        self.spin = (self.vx / self.w) * 360 if thrown else 0.0
        self.jump_t = None
        self.perch_box = None

    # ---------- being eaten ----------
    def handle_mouth(self, mouth):
        if not mouth or self.depth > 0.5 or self.mode in ("eaten",):
            return
        mx, my, opened = mouth
        x1, y1, x2, y2 = self.box()
        near = math.hypot(mx - (x1 + x2) / 2, my - (y1 + y2) / 2) < self.height_px() * 0.55
        if opened > 0.4 and near and self.ready("eat", 4):
            self.mode = "eaten"
            self.eaten_at = self.t
            self.mouth_pos = (mx, my)
            self.vx = self.vy = 0.0
            self.angle = self.spin = 0.0
            self.react("scared", 3)
            self.say("nooo-", 1.0, force=True)
            self.last_interaction = self.t

    def while_eaten(self, mouth):
        if mouth:
            self.mouth_pos = (mouth[0], mouth[1])
        mx, my = self.mouth_pos
        if self.t - self.eaten_at < 2.8:
            # Sucked into your mouth (the renderer shrinks Mochi away)
            self.x = mx
            self.lift = max(0.0, self.floor_y() - (my + self.height_px() / 2))
            return
        # Escapes!
        self.x, self.lift = mx, max(0.0, self.floor_y() - (my + self.height_px() / 2))
        self.launch(self.rng.choice([-1, 1]) * self.w * 0.35, -self.h * 1.1, thrown=True)
        self.react("angry", 4)
        self.say("PTOOEY! don't eat me!!", 2.5, force=True)

    def is_waving(self):
        xs = [x for _, x in self.palm_history]
        if len(xs) < 6 or max(xs) - min(xs) < self.w * 0.05:
            return False
        turns, direction = 0, 0
        for a, b in zip(xs, xs[1:]):
            d = (b > a) - (b < a)
            if d and direction and d != direction:
                turns += 1
            if d:
                direction = d
        return turns >= 3

    def handle_things(self, things, actions):
        if self.mode in ("held", "flying", "eaten"):
            return
        for th in things:
            if th.label in COMMENTS or th.label in FOOD or th.label in TOYS:
                if self.t - self.commented.get(th.label, -1e9) > 120:
                    self.commented[th.label] = self.t
                    self.say(COMMENTS.get(th.label, f"ooh, a {th.label}!"), 3)
            near = self.overlaps(th.box, pad=0.25)
            if th.label in FOOD and near and self.ready("feed", 30):
                actions.append("feed")
                self.react("happy", 3)
                self.say("nom nom nom!", 2.5, force=True)
                self.burst("crumb", 10)
                self.last_interaction = self.t
            if th.label in TOYS and near and self.ready("play", 30):
                actions.append("play")
                self.jump()
                self.react("happy", 3)
                self.say("pounce!", 2.0, force=True)
                self.last_interaction = self.t

    def overlaps(self, box, pad=0.0):
        x1, y1, x2, y2 = self.box(pad)
        return not (box[2] < x1 or box[0] > x2 or box[3] < y1 or box[1] > y2)

    # ---------- doing its own thing ----------
    def autonomous(self, hub, things, person):
        anim = hub.get("animation", "idle")
        if self.mode in ("perch", "visit", "hide", "peek") and self.t < self.mode_until:
            if self.mode == "hide" and person and abs(self.x - person[4]) < self.w * 0.03 and self.depth > 0.9:
                # Reached the spot behind you: peek out from one side.
                self.mode = "peek"
                self.mode_until = self.t + self.rng.uniform(3, 5)
                side = self.rng.choice([-1, 1])
                # Stand just past your edge so about half of Mochi sticks out.
                self.target_x = (person[0] if side < 0 else person[2]) + side * self.height_px() * 0.1
                self.say("peekaboo!", 2.5, force=True)
            elif self.mode == "hide" and person:
                self.target_x, self.target_depth = person[4], 1.0
            return
        if self.mode == "perch":
            self.leave_perch()
        if anim in ("sleep", "sit"):
            self.mode = "rest"
            self.target_x, self.target_depth = self.x, self.depth
            if anim == "sleep" and self.ready("zzz", 1.2):
                x1, y1, x2, _ = self.box()
                self.particles.append(dict(kind="z", x=x2 - 10, y=y1 + 10, vx=12, vy=-30, life=2.0))
            return
        if self.mode not in ("wander", "rest") or self.t < self.mode_until:
            return
        # Time to pick something new to do.
        fast = anim == "run_around"
        choices = ["wander"] * 3
        perchable = [th for th in things if th.label in PERCH and th.box[1] < self.floor_y(0) - self.h * 0.15]
        food = [th for th in things if th.label in FOOD]
        if anim == "look_for_food":
            if food:
                self.visit(food[0], perch=False)
                self.say("FOOD!", 2, force=True)
                return
            self.say(hub.get("bubble", "food...?"), 3)
        if anim in ("explore", "idle") and perchable:
            choices += ["perch"] * 2
        if person and anim in ("explore", "run_around", "idle"):
            choices += ["hide"] * (2 if anim == "explore" else 1)
        pick = self.rng.choice(choices)
        if pick == "perch":
            self.visit(self.rng.choice(perchable), perch=True)
        elif pick == "hide":
            self.mode = "hide"
            self.mode_until = self.t + 10
            self.target_x, self.target_depth = person[4], 1.0
        else:
            self.mode = "wander"
            self.target_x = self.rng.uniform(self.w * 0.1, self.w * 0.9)
            behind_ok = person is not None and self.rng.random() < 0.35
            self.target_depth = 1.0 if behind_ok else 0.0
            self.mode_until = self.t + self.rng.uniform(1.5, 3) if fast else self.t + self.rng.uniform(4, 8)
            if fast:
                self.jump()

    def visit(self, thing, perch):
        self.mode = "visit"
        self.visit_perch = perch
        self.perch_label = thing.label
        self.target_box = thing.box
        self.target_x = (thing.box[0] + thing.box[2]) / 2
        self.target_depth = 0.0
        self.mode_until = self.t + 12

    def leave_perch(self):
        if self.mode == "perch" and self.perch_box:
            self.lift = max(0.0, self.floor_y() - self.perch_box[1])
            self.launch(0.0, -80.0)

    # ---------- movement ----------
    def move(self, dt, things, actions=None):
        speed = self.w * {"chase": 0.45, "come": 0.30, "visit": 0.30, "beg": 0.30}.get(self.mode, 0.16)
        if self.mode in ("held", "eaten"):
            return
        if self.mode == "flying":
            self.fly(dt, actions if actions is not None else [])
            return
        if self.mode == "perch":
            match = [th for th in things if th.label == self.perch_label]
            if match:
                self.perch_seen = self.t
                self.perch_box = min(match, key=lambda th: abs((th.box[0] + th.box[2]) / 2 - self.x)).box
                self.x = min(max(self.x, self.perch_box[0] + 10), self.perch_box[2] - 10)
            elif self.t - self.perch_seen > 1.5:
                self.leave_perch()  # the thing moved away: hop down
            return

        dx = self.target_x - self.x
        if abs(dx) > 3:
            step = math.copysign(min(abs(dx), speed * dt), dx)
            self.x += step
            self.facing = 1 if dx > 0 else -1
        dd = self.target_depth - self.depth
        if abs(dd) > 1e-3:
            self.depth += math.copysign(min(abs(dd), 0.9 * dt), dd)
        self.x = min(max(self.x, self.w * 0.05), self.w * 0.95)

        if self.mode == "visit" and abs(dx) <= 6:
            if self.visit_perch:
                self.mode = "perch"
                self.perch_box = self.target_box
                self.perch_seen = self.t
                self.mode_until = self.t + self.rng.uniform(5, 9)
                self.say(COMMENTS.get(self.perch_label, f"sitting on the {self.perch_label}!"), 2.5, force=True)
            else:
                self.mode = "wander"
                self.mode_until = self.t + 2

        if self.t < self.party_until and self.jump_t is None and self.lift < 1:
            self.facing = -self.facing  # dance: hop and turn
            self.jump()

        # Hops
        self.walk_bob = 0.0
        if self.jump_t is not None:
            p = (self.t - self.jump_t) / 0.55
            if p >= 1:
                self.jump_t = None
                self.lift = 0.0
            else:
                self.lift = math.sin(math.pi * p) * self.h * 0.12
        elif self.mode != "rest" and abs(dx) > 3 and self.lift < 1:
            self.walk_bob = abs(math.sin(self.t * 12)) * self.h * 0.012

    def fly(self, dt, actions):
        if self.thrown:
            self.trail = (self.trail + [(self.x, self.feet_y(), self.angle)])[-6:]
        self.vy += 1800 * dt
        self.x += self.vx * dt
        self.lift -= self.vy * dt
        self.angle = (self.angle + self.spin * dt) % 360
        lo, hi = self.w * 0.05, self.w * 0.95
        if self.x < lo or self.x > hi:  # bounce off the sides of the picture
            self.x = min(max(self.x, lo), hi)
            self.vx = -self.vx * 0.6
            self.spin = -self.spin * 0.7
        top = self.floor_y() - self.height_px()
        if self.lift > top:  # bonk on the top edge
            self.lift = top
            self.vy = abs(self.vy) * 0.5
        if self.lift <= 0:
            self.lift = 0.0
            if self.vy > 700 and self.bounces < 2:
                self.vy = -self.vy * 0.35
                self.vx *= 0.7
                self.bounces += 1
                return
            landed_hard = self.thrown
            self.trail = []
            self.mode = "wander"
            self.mode_until = self.t + 2
            self.target_x = self.x
            self.vx = self.vy = 0.0
            self.angle = self.spin = 0.0
            self.thrown = False
            if landed_hard:
                self.react("stressed", 2)
                self.say("dizzy... again! again!", 2.5, force=True)
                if self.ready("throw", 20):
                    actions.append("play")
            else:
                self.react("stressed", 1.2)
                self.say("oof!", 1.2, force=True)

    def update_particles(self, dt):
        alive = []
        for p in self.particles:
            p["life"] -= dt
            if p["life"] <= 0:
                continue
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            if p["kind"] in ("confetti", "crumb"):
                p["vy"] += 300 * dt
            alive.append(p)
        self.particles = alive[-120:]
