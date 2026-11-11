"""Shared desktop pet interactions, polling and movement for Tk and Qt."""

import math
import random
import subprocess
import sys
import threading
import time

MAX_LINES = 3
TICK_MS = 33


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
        self.next_ball = time.time() + 1
        self.ball_deadline = None
        self.ball_active = False
        self.shutdown_requested = False
        self.adhd_warning_until = None
        self.adhd_mode_started = False

    def hide_for_now(self):
        self.hub.snooze_desktop()
        self.poll_once()

    def do_action(self, action):
        self.state = self.hub.act(action)
        self.say({"feed": "yum!", "play": "wheee!", "pet": "purrr...", "sleep": "zzz",
                  "celebrate": "yay!!"}.get(action, "meow"), 3)

    def on_press(self, event):
        self.drag = (event.x_root, event.y_root, self.x, self.y, False)

    def on_drag(self, event):
        if not self.drag:
            return
        sx, sy, ox, oy, _ = self.drag
        dx, dy = event.x_root - sx, event.y_root - sy
        if abs(dx) + abs(dy) > 4:
            self.drag = (sx, sy, ox, oy, True)
            self.x, self.y = ox + dx, oy + dy
            self.target = None
            self.pause_until = time.time() + 3

    def on_release(self, event):
        if self.drag and not self.drag[4]:
            self.do_action("pet")
        self.drag = None

    def on_ball_click(self, event=None):
        if self.ball_active:
            self.ball_active = False
            self.ball_deadline = None
            self.hide_ball()
            self.next_ball = time.time() + 1

    def update_adhd(self, now):
        if self.state["settings"]["behaviour"] != "adhd":
            if self.ball_active:
                self.ball_active = False
                self.ball_deadline = None
                self.hide_ball()
            if self.adhd_warning_until is not None:
                self.hide_warning()
            self.adhd_warning_until = None
            self.adhd_mode_started = False
            self.next_ball = now + 1
            return
        if not self.shown:
            if self.ball_active:
                self.ball_active = False
                self.hide_ball()
            if self.adhd_warning_until is not None:
                self.hide_warning()
            self.adhd_warning_until = None
            self.adhd_mode_started = False
            return
        if not self.adhd_mode_started:
            self.adhd_mode_started = True
            self.adhd_warning_until = now + 2
            self.hide_ball()
            self.show_warning()
            return
        if self.adhd_warning_until is not None:
            if now < self.adhd_warning_until:
                return
            self.adhd_warning_until = None
            self.hide_warning()
            self.next_ball = now
        if self.ball_active and now >= self.ball_deadline:
            self.ball_active = False
            self.hide_ball()
            self.request_shutdown()
        elif not self.ball_active and now >= self.next_ball:
            self.ball_active = True
            self.ball_deadline = now + 5
            self.show_ball()
            self.say("you have 5 seconds to click it before I shut your laptop down", 5)

    def request_shutdown(self):
        if self.shutdown_requested:
            return
        self.shutdown_requested = True
        command = ["shutdown", "/s", "/t", "0"] if sys.platform == "win32" else ["shutdown", "-h", "now"]
        subprocess.Popen(command)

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
        self.update_adhd(now)

        if self.drag and self.drag[4]:
            pass
        elif behaviour == "follow":
            px, py = self.pointer_xy()
            goal_x, goal_y = px - self.width / 2 + 70, py - self.height + 30
            self.step_towards(goal_x, goal_y, speed=7, stop=50)
        elif behaviour in ("wander", "adhd") and (
            behaviour == "adhd" or animation not in ("sleep", "sit")
        ):
            if self.target is None and now > self.pause_until:
                margin = 20
                min_y = margin if behaviour == "adhd" else self.screen_h * 0.25
                max_y = self.screen_h - self.height - margin
                self.target = (random.uniform(margin, self.screen_w - self.width - margin),
                               random.uniform(min_y, max_y))
            if self.target:
                speed = 18.0 if behaviour == "adhd" else {"play": 4.5, "explore": 3.5}.get(animation, 2.0)
                if self.step_towards(*self.target, speed=speed, stop=4):
                    self.target = None
                    rest = (0.05, 0.2) if behaviour == "adhd" else (
                        (1, 3) if animation in ("play", "explore") else (4, 9)
                    )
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
        image = self.load_image(self.state["emotion"], self.facing)
        if self.moving:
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
