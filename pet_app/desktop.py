"""Transparent, always-on-top Mochi that lives on your desktop (tkinter)."""

import math
import random
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont

from pet_app.hub import SPRITES

KEY = "#ff00fe"  # this colour is made see-through on Windows
MAX_LINES = 3  # longest bubble before text gets shortened
TICK_MS = 33


class DesktopCat:
    def __init__(self, hub, open_page):
        self.hub = hub
        self.open_page = open_page
        if sys.platform == "win32":
            try:  # use real pixels so the cursor position lines up with high-DPI screens
                import ctypes

                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                pass

        self.root = tk.Tk()
        self.root.title("Mochi")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=KEY)
        try:
            self.root.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass  # not Windows: the cat just gets a coloured box

        # Size the font in pixels (negative size) so Windows display scaling
        # doesn't make the text huge next to the cat.
        self.font = tkfont.Font(root=self.root, family="Segoe UI", size=-14, weight="bold")
        self.line_h = self.font.metrics("linespace")
        self.bubble_h = MAX_LINES * self.line_h + 52  # text + padding + thought dots
        self.images = {}
        self.state = hub.state()
        self.sprite_h = self.load_image("happy", "right").height()
        self.width = 240
        self.height = self.bubble_h + self.sprite_h + 24
        self.canvas = tk.Canvas(self.root, width=self.width, height=self.height, bg=KEY, highlightthickness=0, bd=0)
        self.canvas.pack()
        self.sprite = self.canvas.create_image(self.width // 2, self.height - 4, anchor="s")
        self.bubble_items = []

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()
        self.x = float(self.screen_w - self.width - 60)
        self.y = float(self.screen_h - self.height - 50)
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

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Double-Button-1>", lambda e: self.open_page())
        self.canvas.bind("<Button-3>", self.on_menu)
        self.canvas.bind("<Enter>", lambda e: setattr(self, "hovering", True))
        self.canvas.bind("<Leave>", lambda e: setattr(self, "hovering", False))
        self.build_menu()

        self.root.withdraw()
        self.root.geometry(f"{self.width}x{self.height}+{int(self.x)}+{int(self.y)}")
        self.root.after(100, self.poll)
        self.root.after(TICK_MS, self.tick)

    # ---------- images ----------
    def load_image(self, emotion, facing):
        size = self.state["settings"]["size"]
        cat = self.state["settings"]["cat"]
        key = (cat, emotion, facing, size)
        if key not in self.images:
            folder = SPRITES / cat / ("small" if size == "small" else "")
            name = f"{emotion}_left.png" if facing == "left" and size == "small" else f"{emotion}.png"
            self.images[key] = tk.PhotoImage(file=str(folder / name))
        return self.images[key]

    def resize_for_size(self):
        h = self.load_image("happy", "right").height()
        if h != self.sprite_h:
            self.sprite_h = h
            self.height = self.bubble_h + h + 24
            self.canvas.config(height=self.height)
            self.root.geometry(f"{self.width}x{self.height}")

    # ---------- menu ----------
    def build_menu(self):
        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="Open Mochi page", command=self.open_page)
        self.menu.add_separator()
        self.behaviour = tk.StringVar(value=self.state["settings"]["behaviour"])
        for value, label in [("wander", "Wander"), ("sit", "Sit"), ("follow", "Follow cursor")]:
            self.menu.add_radiobutton(label=label, value=value, variable=self.behaviour,
                                      command=lambda v=value: self.hub.update_settings({"behaviour": v}))
        self.menu.add_separator()
        self.peek_on = tk.BooleanVar(value=self.state["settings"]["peek"])
        self.menu.add_checkbutton(label="Let Mochi peek at my screen", variable=self.peek_on,
                                  command=lambda: self.hub.update_settings({"peek": self.peek_on.get()}))
        self.menu.add_command(label="Peek now", command=lambda: self.start_peek(force=True))
        self.menu.add_separator()
        for action in ["feed", "play", "pet", "sleep", "celebrate"]:
            self.menu.add_command(label=action.title(), command=lambda a=action: self.do_action(a))
        self.menu.add_separator()
        self.menu.add_command(label="Hide (until next minimize)", command=self.hide_for_now)
        self.menu.add_command(label="Quit Mochi", command=self.quit)

    def on_menu(self, event):
        self.behaviour.set(self.state["settings"]["behaviour"])
        self.peek_on.set(self.state["settings"]["peek"])
        self.menu.tk_popup(event.x_root, event.y_root)

    def hide_for_now(self):
        self.hub.snooze_desktop()
        self.poll_once()

    def quit(self):
        self.root.destroy()

    def do_action(self, action):
        self.state = self.hub.act(action)
        self.say({"feed": "yum!", "play": "wheee!", "pet": "purrr...", "sleep": "zzz",
                  "celebrate": "yay!!"}.get(action, "meow"), 3)

    # ---------- mouse ----------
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

    # ---------- bubble ----------
    def say(self, text, seconds=5):
        self.bubble_text = text
        self.bubble_until = time.time() + seconds

    def draw_bubble(self, text):
        for item in self.bubble_items:
            self.canvas.delete(item)
        self.bubble_items = []
        if not text:
            return
        cx = self.width // 2
        text = self.fit_text(text, self.width - 44)
        label = self.canvas.create_text(cx, self.bubble_h - 34, text=text, anchor="s", width=self.width - 44,
                                        justify="center", font=self.font, fill="#2f2340")
        x1, y1, x2, y2 = self.canvas.bbox(label)
        pad_x, pad_y = 12, 6
        box = self.rounded(x1 - pad_x, y1 - pad_y, x2 + pad_x, y2 + pad_y, min(18, (y2 - y1) // 2 + pad_y))
        dot1 = self.canvas.create_oval(cx - 14, y2 + 11, cx - 3, y2 + 22, fill="white", outline="#4a3a60", width=2)
        dot2 = self.canvas.create_oval(cx - 22, y2 + 25, cx - 15, y2 + 32, fill="white", outline="#4a3a60", width=2)
        self.canvas.tag_raise(label)
        self.bubble_items = [box, label, dot1, dot2]

    def fit_text(self, text, width):
        """Wrap like the canvas will, and trim to MAX_LINES so it never gets cut off."""
        lines, line = [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if line and self.font.measure(trial) > width:
                lines.append(line)
                line = word
            else:
                line = trial
        if line:
            lines.append(line)
        if len(lines) > MAX_LINES:
            last = lines[MAX_LINES - 1]
            while last and self.font.measure(last + "...") > width:
                last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
            lines = lines[: MAX_LINES - 1] + [last + "..."]
        return "\n".join(lines)

    def rounded(self, x1, y1, x2, y2, r):
        points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
                  x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.canvas.create_polygon(points, smooth=True, fill="white", outline="#4a3a60", width=2)

    # ---------- state polling ----------
    def poll(self):
        self.poll_once()
        if self.shown and self.hub.can_peek() and time.time() >= self.next_peek:
            self.start_peek()
        self.root.after(500, self.poll)

    # ---------- peeking at the screen ----------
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
            self.root.deiconify()
            self.root.attributes("-topmost", True)
        elif not should_show and self.shown:
            self.shown = False
            self.root.withdraw()

    # ---------- movement ----------
    def tick(self):
        self.root.after(TICK_MS, self.tick)
        if not self.shown:
            return
        self.t += TICK_MS / 1000
        now = time.time()
        behaviour = self.state["settings"]["behaviour"]
        animation = self.state["animation"]
        self.moving = False

        if self.drag and self.drag[4]:
            pass
        elif behaviour == "follow":
            px, py = self.root.winfo_pointerxy()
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
        image = self.load_image(self.state["emotion"], self.facing)
        if self.canvas.itemcget(self.sprite, "image") != str(image):
            self.canvas.itemconfig(self.sprite, image=image)
        if self.moving:
            bob = -abs(math.sin(self.t * 9)) * 8
        elif animation == "play":
            bob = -abs(math.sin(self.t * 6)) * 12
        else:
            bob = math.sin(self.t * 2) * 1.5
        self.canvas.coords(self.sprite, self.width // 2, self.height - 4 + bob)

        self.x = max(-self.width / 2, min(self.screen_w - self.width / 2, self.x))
        self.y = max(-self.bubble_h, min(self.screen_h - self.height + 10, self.y))
        offset = 0
        if self.entering > 0:
            offset = self.entering * (self.height + 40)
            self.entering = max(0.0, self.entering - 0.06)
        self.root.geometry(f"+{int(self.x)}+{int(self.y + offset)}")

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

    def run(self):
        def keep_alive():  # lets Ctrl+C in the terminal stop the app
            self.root.after(300, keep_alive)

        keep_alive()
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            pass
