"""Transparent, always-on-top Mochi that lives on your desktop (tkinter)."""

import random
import sys
import tkinter as tk
import tkinter.font as tkfont

from pet_app.desktop_common import DesktopBehaviour, MAX_LINES, TICK_MS
from pet_app.hub import SPRITES

KEY = "#ff00fe"  # this colour is made see-through on Windows


class DesktopCat(DesktopBehaviour):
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
        self.root.withdraw()
        self.root.title("Mochi")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.background = KEY
        if sys.platform == "win32":
            self.root.attributes("-transparentcolor", KEY)
        self.root.configure(bg=self.background)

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
        self.canvas = tk.Canvas(self.root, width=self.width, height=self.height, bg=self.background, highlightthickness=0, bd=0)
        self.canvas.pack()
        self.ball_window = tk.Toplevel(self.root)
        self.ball_window.withdraw()
        self.ball_window.overrideredirect(True)
        self.ball_window.attributes("-topmost", True)
        self.ball_window.configure(bg=KEY)
        if sys.platform == "win32":
            self.ball_window.attributes("-transparentcolor", KEY)
        self.ball_image = tk.PhotoImage(file=str(SPRITES.parent / "assets" / "adhd_face.png")).zoom(2, 2)
        self.ball_width = self.ball_image.width()
        self.ball_height = self.ball_image.height()
        self.ball_canvas = tk.Canvas(self.ball_window, width=self.ball_width, height=self.ball_height,
                                     bg=KEY, highlightthickness=0)
        self.ball_canvas.pack()
        self.ball_canvas.create_image(0, 0, image=self.ball_image, anchor="nw")
        self.ball_window.bind("<Button-1>", self.on_ball_click)
        self.warning_window = tk.Toplevel(self.root)
        self.warning_window.withdraw()
        self.warning_window.overrideredirect(True)
        self.warning_window.attributes("-topmost", True)
        self.warning_canvas = tk.Canvas(self.warning_window, bg="#b00016", highlightthickness=0)
        self.warning_canvas.pack(fill="both", expand=True)
        self.sprite = self.canvas.create_image(self.width // 2, self.height - 4, anchor="s")
        self.bubble_items = []

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()
        self.x = float(self.screen_w - self.width - 60)
        self.y = float(self.screen_h - self.height - 50)
        self.init_motion()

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
        for value, label in [("wander", "Wander"), ("sit", "Sit"), ("follow", "Follow cursor"), ("adhd", "ADHD mode")]:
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
        return "break"

    def quit(self):
        self.root.destroy()

    # ---------- bubble ----------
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

    def rounded(self, x1, y1, x2, y2, r):
        points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
                  x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.canvas.create_polygon(points, smooth=True, fill="white", outline="#4a3a60", width=2)

    def measure_text(self, text):
        return self.font.measure(text)

    def call_later(self, milliseconds, callback):
        self.root.after(milliseconds, callback)

    def show_window(self):
        self.root.deiconify()
        self.root.attributes("-topmost", True)

    def hide_window(self):
        self.root.withdraw()

    def pointer_xy(self):
        return self.root.winfo_pointerxy()

    def draw_sprite(self, image, bob):
        if self.canvas.itemcget(self.sprite, "image") != str(image):
            self.canvas.itemconfig(self.sprite, image=image)
        self.canvas.coords(self.sprite, self.width // 2, self.height - 4 + bob)

    def position_window(self, x, y):
        self.root.geometry(f"+{x}+{y}")

    def show_ball(self):
        x = random.randint(0, max(0, self.screen_w - self.ball_width))
        y = random.randint(0, max(0, self.screen_h - self.ball_height))
        self.ball_window.geometry(f"{self.ball_width}x{self.ball_height}+{x}+{y}")
        self.ball_window.deiconify()

    def hide_ball(self):
        self.ball_window.withdraw()

    def show_warning(self):
        self.warning_window.geometry(f"{self.screen_w}x{self.screen_h}+0+0")
        self.warning_canvas.config(width=self.screen_w, height=self.screen_h)
        self.warning_canvas.configure(bg="#b00016")
        self.warning_canvas.create_rectangle(0, 0, self.screen_w, 105, fill="#171717", outline="")
        self.warning_canvas.create_rectangle(0, 0, self.screen_w, 12, fill="#ffd43b", outline="")
        self.warning_canvas.create_rectangle(0, 93, self.screen_w, 105, fill="#ffd43b", outline="")
        self.warning_canvas.create_text(self.screen_w // 2, 54, text="⚠  SYSTEM WARNING  ⚠", fill="#ffd43b",
                                        font=("Segoe UI", 28, "bold"))
        self.warning_canvas.create_text(self.screen_w // 2, self.screen_h // 2,
                                        text="JEEVAN IS HERE", fill="white",
                                        font=("Segoe UI Black", 64, "bold"))
        self.warning_window.deiconify()
        self.warning_window.lift()

    def hide_warning(self):
        self.warning_window.withdraw()

    def run(self):
        def keep_alive():  # lets Ctrl+C in the terminal stop the app
            self.root.after(300, keep_alive)

        keep_alive()
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            pass
