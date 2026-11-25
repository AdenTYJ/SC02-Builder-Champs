"""Shared desktop pet interactions, polling and movement for Tk and Qt."""

import math
import random
import threading
import time

MAX_LINES = 3
TICK_MS = 33

# Throwing Mochi around: pixels per tick (33 ms)
GRAVITY = 1.5
BOUNCE_WALL = 0.7      # keeps 70% of its speed after hitting a side or the top
BOUNCE_FLOOR = 0.5
FLOOR_FRICTION = 0.86
MAX_SPEED = 70
THROW_MIN = 6          # slower than this on release is a gentle drop: Mochi stays where you put it
SAMPLE_WINDOW = 0.1    # seconds of mouse movement used to measure how hard you threw


class DesktopBehaviour:
    def init_motion(self):
        self.target = None
        self.pause_until = time.time() + 2
        self.facing = "right"
        self.moving = False
        self.t = 0.0
        self.shown = False
        self.entering = 0.0
        self.bubble_text = ""
        self.bubble_until = time.time() + 5
        self.next_bubble = time.time() + 20
        self.hovering = False
        self.drag = None
        self.peeking = False
        self.next_peek = time.time() + 20
        self.seen_peek = None
        self.fly = None          # [vx, vy] while Mochi is flying through the air
        self.samples = []        # recent (time, x, y) of the mouse while dragging
        self.face = None         # (emotion, until): a quick face that overrides its mood
        self.throws = []         # when it was thrown recently (too many and it gets grumpy)
        self.last_play_reward = 0.0

    def hide_for_now(self):
        self.hub.snooze_desktop()
        self.poll_once()

    def do_action(self, action):
        self.state = self.hub.act(action)
        self.say({"feed": "yum!", "play": "wheee!", "pet": "purrr...", "sleep": "zzz",
                  "celebrate": "yay!!"}.get(action, "meow"), 3)

    def on_press(self, event):
        caught = self.fly is not None
        self.fly = None  # you can catch it mid-air
        self.drag = (event.x_root, event.y_root, self.x, self.y, caught)
        self.samples = [(time.monotonic(), event.x_root, event.y_root)]
        if caught:
            self.say(random.choice(["caught me!", "eep!", "hehe"]), 2)

    def on_drag(self, event):
        if not self.drag:
            return
        sx, sy, ox, oy, _ = self.drag
        dx, dy = event.x_root - sx, event.y_root - sy
        if self.drag[4] or abs(dx) + abs(dy) > 4:
            if not self.drag[4] and random.random() < 0.5:
                self.say(random.choice(["whoa!", "put me down!", "hehe", "where are we going?"]), 2)
            self.drag = (sx, sy, ox, oy, True)
            self.x, self.y = ox + dx, oy + dy
            self.target = None
            self.pause_until = time.time() + 3
            now = time.monotonic()
            self.samples.append((now, event.x_root, event.y_root))
            self.samples = [s for s in self.samples if now - s[0] <= 0.25]

    def on_release(self, event):
        if self.drag and not self.drag[4]:
            self.do_action("pet")
        elif self.drag:
            vx, vy = self.throw_velocity(event)
            if math.hypot(vx, vy) >= THROW_MIN:
                self.throw(vx, vy)
        self.drag = None
        self.samples = []

    # ---------- throwing ----------
    def throw_velocity(self, event):
        """How fast your hand was moving just before you let go, in pixels per tick."""
        now = time.monotonic()
        points = self.samples + [(now, event.x_root, event.y_root)]
        recent = [p for p in points if now - p[0] <= SAMPLE_WINDOW] or points[-2:]
        t0, x0, y0 = recent[0]
        dt = max(now - t0, 1 / 120)
        if now - points[-2][0] > 0.15:  # you stopped moving before letting go: a drop, not a throw
            return 0.0, 0.0
        scale = TICK_MS / 1000 / dt
        vx, vy = (event.x_root - x0) * scale, (event.y_root - y0) * scale
        speed = math.hypot(vx, vy)
        if speed > MAX_SPEED:
            vx, vy = vx * MAX_SPEED / speed, vy * MAX_SPEED / speed
        return vx, vy

    def throw(self, vx, vy):
        now = time.time()
        self.fly = [vx, vy]
        self.target = None
        self.throws = [t for t in self.throws if now - t < 60] + [now]
        self.facing = "left" if vx < 0 else "right"
        if len(self.throws) >= 6:
            self.say(random.choice(["stop throwing me!!", "i'm getting dizzy...", "hmph!"]), 3)
        else:
            self.say(random.choice(["wheeee!", "aaaah!", "weee!", "i can fly!"]), 2)

    def floor_y(self):
        """Window y where Mochi's feet touch the bottom of the screen (above the taskbar)."""
        return self.work_bottom() - self.height + 4

    def work_bottom(self):
        return self.screen_h - 48  # renderers can do better (real taskbar / dock position)

    def fly_step(self):
        """One tick of flight: gravity, bouncing off the screen edges, then landing."""
        vx, vy = self.fly
        vy = min(vy + GRAVITY, MAX_SPEED)
        self.x += vx
        self.y += vy
        half = max(30, self.sprite_h * 0.45)  # roughly half of Mochi's body
        left, right = -self.width / 2 + half, self.screen_w - self.width / 2 - half
        top, floor = -self.bubble_h, self.floor_y()  # top: Mochi's head reaches the top of the screen
        hit = False
        if self.x < left or self.x > right:
            self.x = left if self.x < left else right
            hit = abs(vx) > 8
            vx = -vx * BOUNCE_WALL
        if self.y < top:
            self.y, vy = top, -vy * BOUNCE_WALL
            hit = True
        on_floor = False
        if self.y >= floor:
            self.y = floor
            if vy > 3:
                hit = hit or vy > 12
                vy = -vy * BOUNCE_FLOOR
            else:
                vy = 0
                on_floor = True
            vx *= FLOOR_FRICTION
        if hit and random.random() < 0.4:
            self.say(random.choice(["oof!", "boing!", "ouch!", "bonk"]), 1)
        self.facing = "left" if vx < -0.5 else "right" if vx > 0.5 else self.facing
        self.fly = [vx, vy]
        if on_floor and abs(vx) < 0.6:
            self.land()

    def land(self):
        self.fly = None
        now = time.time()
        self.pause_until = now + 3
        grumpy = len([t for t in self.throws if now - t < 60]) >= 6
        tired = self.state.get("stats", {}).get("energy", 70) < 30
        if grumpy:
            self.face = ("angry", now + 4)
            self.say(random.choice(["hmph. enough!", "no more throwing...", "my head is spinning"]), 4)
        else:
            self.face = ("scared", now + 1.5)
            if tired:
                self.say(random.choice(["so dizzy... and sleepy", "can i nap now?"]), 3)
            else:
                self.say(random.choice(["@_@", "whoa... dizzy", "again! again!", "that was fun!"]), 3)
            if now - self.last_play_reward > 60:  # a good throw counts as playing with Mochi
                self.last_play_reward = now
                try:
                    self.state = self.hub.act("play")
                except Exception:
                    pass

    def say(self, text, seconds=5):
        self.bubble_text = text
        self.bubble_until = time.time() + seconds

    def fit_text(self, text, width):
        """Wrap like the canvas will, and trim to MAX_LINES so it never gets cut off."""
        lines, line = [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if line and self.measure_text(trial) > width:
                lines.append(line)
                line = word
            else:
                line = trial
        if line:
            lines.append(line)
        if len(lines) > MAX_LINES:
            last = lines[MAX_LINES - 1]
            while last and self.measure_text(last + "...") > width:
                last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
            lines = lines[: MAX_LINES - 1] + [last + "..."]
        return "\n".join(lines)

    def poll(self):
        self.poll_once()
        if self.shown and self.hub.can_peek() and time.time() >= self.next_peek:
            self.start_peek()
        self.call_later(500, self.poll)

    def start_peek(self, force=False):
        if self.peeking:
            return
        if not self.hub.can_peek() and not (force and self.state.get("gemini")):
            if force:
                self.say("need my API key to peek...", 4)
            return
        self.peeking = True
        self.next_peek = time.time() + self.state["settings"]["peek_minutes"] * 60
        self.say("*peeks*", 3)

        def work():
            from pet_app.peek import capture_screen

            try:
                self.hub.peek_comment(capture_screen())
            except Exception as exc:  # network, quota, missing Pillow...
                print(f"Mochi couldn't peek: {exc}")
            finally:
                self.peeking = False

        threading.Thread(target=work, daemon=True).start()

    def poll_once(self):
        old_animation = self.state.get("animation")
        self.state = self.hub.state()
        self.resize_for_size()
        if self.state["animation"] != old_animation:
            self.say(self.state["bubble"], 5)
        peek = self.state.get("last_peek")
        if peek and peek["at"] != self.seen_peek:
            self.seen_peek = peek["at"]
            if self.shown:
                self.say(peek["text"], 8)
        should_show = self.state["desktop_visible"]
        if should_show and not self.shown:
            self.shown = True
            self.entering = 1.0  # slide in from below
            self.next_peek = max(self.next_peek, time.time() + 20)
            self.say("hi!", 3)
            self.show_window()
        elif not should_show and self.shown:
            self.shown = False
            self.hide_window()

    def tick(self):
        self.call_later(TICK_MS, self.tick)
        if not self.shown:
            return
        self.t += TICK_MS / 1000
        now = time.time()
        behaviour = self.state["settings"]["behaviour"]
        animation = self.state["animation"]
        self.moving = False

        if self.drag and self.drag[4]:
            pass
        elif self.fly is not None:
            self.fly_step()
        elif behaviour == "follow":
            px, py = self.pointer_xy()
            goal_x, goal_y = px - self.width / 2 + 70, py - self.height + 30
            self.step_towards(goal_x, goal_y, speed=7, stop=50)
        elif behaviour == "wander" and animation not in ("sleep", "sit"):
            if self.target is None and now > self.pause_until:
                margin = 20
                self.target = (random.uniform(margin, self.screen_w - self.width - margin),
                               random.uniform(self.screen_h * 0.25, self.screen_h - self.height - 50))
            if self.target:
                speed = {"play": 4.5, "explore": 3.5}.get(animation, 2.0)
                if self.step_towards(*self.target, speed=speed, stop=4):
                    self.target = None
                    rest = (1, 3) if animation in ("play", "explore") else (4, 9)
                    self.pause_until = now + random.uniform(*rest)

        # periodic thought bubble
        if now > self.next_bubble:
            self.say(self.state["bubble"], 5)
            self.next_bubble = now + random.uniform(18, 35)
        text = self.bubble_text if (now < self.bubble_until or self.hovering) else ""
        if self.hovering and now >= self.bubble_until:
            text = self.state["bubble"]
        if text != getattr(self, "_drawn_text", None):
            self.draw_bubble(text)
            self._drawn_text = text

        # sprite + little hop / breathing
        emotion = self.state["emotion"]
        if self.drag and self.drag[4]:
            emotion = "scared"  # dangling from your cursor
        elif self.fly is not None:
            emotion = "scared" if len(self.throws) < 6 else "angry"
        elif self.face and now < self.face[1]:
            emotion = self.face[0]
        image = self.load_image(emotion, self.facing)
        if self.fly is not None or (self.drag and self.drag[4]):
            bob = math.sin(self.t * 25) * 3  # wiggling
        elif self.face and now < self.face[1]:
            bob = math.sin(self.t * 14) * 4  # dizzy wobble
        elif self.moving:
            bob = -abs(math.sin(self.t * 9)) * 8
        elif animation == "play":
            bob = -abs(math.sin(self.t * 6)) * 12
        else:
            bob = math.sin(self.t * 2) * 1.5
        self.draw_sprite(image, bob)

        self.x = max(-self.width / 2, min(self.screen_w - self.width / 2, self.x))
        self.y = max(-self.bubble_h, min(self.screen_h - self.height + 10, self.y))
        offset = 0
        if self.entering > 0:
            offset = self.entering * (self.height + 40)
            self.entering = max(0.0, self.entering - 0.06)
        self.position_window(int(self.x), int(self.y + offset))

    def step_towards(self, gx, gy, speed, stop):
        dx, dy = gx - self.x, gy - self.y
        dist = math.hypot(dx, dy)
        if dist <= stop:
            return True
        step = min(speed, dist)
        self.x += dx / dist * step
        self.y += dy / dist * step
        if abs(dx) > 2:
            self.facing = "left" if dx < 0 else "right"
        self.moving = True
        return False
