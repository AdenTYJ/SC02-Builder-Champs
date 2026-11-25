"""Draws Mochi into the camera image, hidden by your body when it's behind you."""

import math
from pathlib import Path

import cv2
import numpy as np

SPRITES = Path(__file__).resolve().parents[1] / "sprites"
STAT_COLORS = {  # BGR
    "energy": (250, 165, 96),
    "fullness": (11, 158, 245),
    "happiness": (182, 114, 244),
    "social": (153, 211, 52),
    "curiosity": (250, 139, 167),
}
INK = (64, 35, 47)
HELP = [
    "Stroke Mochi: pet | Poke it with a finger | Pinch Mochi: pick up",
    "Pinch, swing and let go: throw | Fast open hand: swat",
    "Point one finger: laser dot to chase | Fist: treat, then open hand to give",
    "Both hands heart: love | Clap: startle, clap twice: party",
    "Open palm: come here | Wave: say hi | Thumbs up / down",
    "Peace sign: hide & seek | Kiss, wink or smile at it",
    "Hold it to your mouth and open wide: eat it | Show it food or a ball!",
    "Keys: F feed, P play, S sleep, C celebrate | N next cat, D debug view | H hide this help, Q quit",
]


class Renderer:
    def __init__(self):
        self.cache = {}

    def sprite(self, cat, emotion, height, flip):
        key = (cat, emotion, int(height) // 4 * 4, flip)
        if key not in self.cache:
            img = cv2.imread(str(SPRITES / cat / f"{emotion}.png"), cv2.IMREAD_UNCHANGED)
            if img is None:
                img = cv2.imread(str(SPRITES / "brown" / "happy.png"), cv2.IMREAD_UNCHANGED)
            hgt = max(8, key[2])
            wid = max(8, int(img.shape[1] * hgt / img.shape[0]))
            img = cv2.resize(img, (wid, hgt), interpolation=cv2.INTER_AREA)
            if flip:
                img = cv2.flip(img, 1)
            if len(self.cache) > 200:
                self.cache.clear()
            self.cache[key] = img
        return self.cache[key]

    # ---------- main ----------
    def draw(self, frame, mochi, seen, hub_state, show_help=True, debug=False, fps=0.0):
        out = frame.copy()
        mask = seen.person_mask
        behind = mochi.depth > 0.5
        occlusion = None
        if behind and mask is not None:
            occlusion = cv2.GaussianBlur(mask, (7, 7), 0)  # soft edge around you

        self.draw_shadow(out, mochi, occlusion)
        emotion = mochi.emotion(hub_state.get("emotion", "reassuring"))
        cat = hub_state.get("settings", {}).get("cat", "brown")
        bob = getattr(mochi, "walk_bob", 0.0)
        breathe = 1.0 + (0.02 * math.sin(mochi.t * 2.2) if mochi.mode == "rest" else 0.0)
        sprite = self.sprite(cat, emotion, mochi.height_px() * breathe, mochi.facing < 0)
        body_y = mochi.feet_y() - sprite.shape[0] / 2 - bob  # centre of Mochi
        visible = True
        if mochi.mode == "eaten":
            # Shrinks into your mouth, then stays inside until it escapes
            p = (mochi.t - mochi.eaten_at) / 0.45
            visible = p < 1
            if visible:
                sprite = self.resize(sprite, 1 - 0.9 * p, 1 - 0.9 * p)
        elif mochi.t < mochi.squash_until:
            sprite = self.resize(sprite, 1.12, 0.85)  # squish when poked
            body_y += sprite.shape[0] * 0.08
        if mochi.angle:
            sprite = self.rotate(sprite, mochi.angle)
        x = int(mochi.x - sprite.shape[1] / 2)
        y = int(body_y - sprite.shape[0] / 2)
        if mochi.mode == "flying" and mochi.trail:
            # Faded copies along the path, so you can see how fast it's going
            base = self.sprite(cat, emotion, mochi.height_px() * 0.9, mochi.facing < 0)
            for k, (tx, ty, ang) in enumerate(mochi.trail[:-1]):
                ghost = self.rotate(base, ang) if ang else base
                gx = int(tx - ghost.shape[1] / 2)
                gy = int(ty - mochi.height_px() / 2 - ghost.shape[0] / 2)
                self.blend(out, ghost, gx, gy, occlusion, opacity=0.08 + 0.05 * k)
        if visible:
            self.blend(out, sprite, x, y, occlusion)

        self.draw_props(out, mochi)
        self.draw_particles(out, mochi)
        if mochi.bubble and mochi.bubble.until > mochi.t and not (behind and mochi.mode == "hide"):
            top = mochi.mouth_pos[1] - 20 if mochi.mode == "eaten" and mochi.mouth_pos else int(mochi.feet_y() - mochi.height_px())
            self.draw_bubble(out, mochi.bubble.text, mochi.x, top)
        if debug:
            self.draw_debug(out, seen)
        self.draw_hud(out, hub_state, mochi, fps)
        if show_help:
            self.draw_help(out)
        return out

    @staticmethod
    def resize(sprite, fx, fy):
        w = max(2, int(sprite.shape[1] * fx))
        h = max(2, int(sprite.shape[0] * fy))
        return cv2.resize(sprite, (w, h), interpolation=cv2.INTER_AREA)

    @staticmethod
    def rotate(sprite, angle):
        h, w = sprite.shape[:2]
        size = int(math.hypot(w, h)) + 2
        canvas = np.zeros((size, size, 4), np.uint8)
        ox, oy = (size - w) // 2, (size - h) // 2
        canvas[oy:oy + h, ox:ox + w] = sprite
        m = cv2.getRotationMatrix2D((size / 2, size / 2), -angle, 1.0)
        return cv2.warpAffine(canvas, m, (size, size), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))

    def blend(self, out, sprite, x, y, occlusion=None, opacity=1.0):
        H, W = out.shape[:2]
        sh, sw = sprite.shape[:2]
        x1, y1, x2, y2 = max(0, x), max(0, y), min(W, x + sw), min(H, y + sh)
        if x1 >= x2 or y1 >= y2:
            return
        crop = sprite[y1 - y:y2 - y, x1 - x:x2 - x]
        alpha = crop[:, :, 3:4].astype(np.float32) / 255.0 * opacity
        if occlusion is not None:
            alpha = alpha * (1.0 - np.clip(occlusion[y1:y2, x1:x2, None], 0, 1))
        region = out[y1:y2, x1:x2].astype(np.float32)
        out[y1:y2, x1:x2] = (region * (1 - alpha) + crop[:, :, :3].astype(np.float32) * alpha).astype(np.uint8)

    def draw_shadow(self, out, mochi, occlusion):
        if mochi.mode in ("held", "perch", "eaten"):
            return
        hgt = mochi.height_px()
        cx, cy = int(mochi.x), int(mochi.floor_y())
        rx, ry = int(hgt * 0.32 * max(0.4, 1 - mochi.lift / (mochi.h * 0.3))), int(hgt * 0.06)
        if rx < 2:
            return
        layer = np.zeros(out.shape[:2], np.float32)
        cv2.ellipse(layer, (cx, cy), (rx, max(1, ry)), 0, 0, 360, 0.35, -1)
        layer = cv2.GaussianBlur(layer, (0, 0), max(1, ry))
        if occlusion is not None:
            layer *= 1 - np.clip(occlusion, 0, 1)
        out[:] = (out.astype(np.float32) * (1 - layer[:, :, None])).astype(np.uint8)

    # ---------- overlays ----------
    def draw_bubble(self, out, text, cx, top):
        H, W = out.shape[:2]
        font, scale, thick = cv2.FONT_HERSHEY_SIMPLEX, max(0.5, W / 1700), 2 if W > 900 else 1
        max_w = int(W * 0.28)
        lines, line = [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if line and cv2.getTextSize(trial, font, scale, thick)[0][0] > max_w:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
        lines = lines[:3]
        sizes = [cv2.getTextSize(l, font, scale, thick)[0] for l in lines]
        lh = max(s[1] for s in sizes) + int(10 * scale + 6)
        bw = max(s[0] for s in sizes) + 28
        bh = lh * len(lines) + 16
        bx = int(min(max(cx - bw / 2, 6), W - bw - 6))
        by = int(max(6, top - bh - 28))
        overlay = out.copy()
        cv2.rectangle(overlay, (bx + 12, by), (bx + bw - 12, by + bh), (255, 255, 255), -1)
        cv2.rectangle(overlay, (bx, by + 12), (bx + bw, by + bh - 12), (255, 255, 255), -1)
        for cx_, cy_ in [(bx + 12, by + 12), (bx + bw - 12, by + 12), (bx + 12, by + bh - 12), (bx + bw - 12, by + bh - 12)]:
            cv2.circle(overlay, (cx_, cy_), 12, (255, 255, 255), -1)
        dot_x = int(min(max(cx - 8, bx + 10), bx + bw - 10))
        cv2.circle(overlay, (dot_x, by + bh + 9), 7, (255, 255, 255), -1)
        cv2.circle(overlay, (dot_x - 8, by + bh + 22), 4, (255, 255, 255), -1)
        cv2.addWeighted(overlay, 0.92, out, 0.08, 0, out)
        for i, l in enumerate(lines):
            cv2.putText(out, l, (bx + 14, by + 8 + lh * (i + 1) - 6), font, scale, INK, thick, cv2.LINE_AA)

    def draw_props(self, out, mochi):
        """The laser dot on your fingertip and the pretend treat in your fist."""
        if mochi.laser:
            x, y = int(mochi.laser[0]), int(mochi.laser[1])
            glow = out.copy()
            cv2.circle(glow, (x, y), 22, (40, 40, 255), -1, cv2.LINE_AA)
            cv2.addWeighted(glow, 0.35, out, 0.65, 0, out)
            cv2.circle(out, (x, y), 8, (30, 30, 255), -1, cv2.LINE_AA)
            cv2.circle(out, (x, y), 3, (220, 220, 255), -1, cv2.LINE_AA)
        if mochi.mode == "beg" and mochi.last_fist and mochi.t - mochi.last_fist[1] < 0.3:
            x, y = int(mochi.last_fist[0][0]), int(mochi.last_fist[0][1])
            cv2.circle(out, (x, y), 16, (60, 130, 200), -1, cv2.LINE_AA)  # cookie
            cv2.circle(out, (x, y), 16, (30, 80, 140), 2, cv2.LINE_AA)
            for dx, dy in [(-6, -4), (5, -6), (0, 5), (7, 4)]:
                cv2.circle(out, (x + dx, y + dy), 2, (20, 40, 70), -1, cv2.LINE_AA)

    def draw_particles(self, out, mochi):
        for p in mochi.particles:
            x, y, life = int(p["x"]), int(p["y"]), p["life"]
            if p["kind"] == "heart":
                s = int(7 + 6 * (1.4 - life))
                pts = np.array([[x, y + s], [x - s, y], [x - s // 2, y - s // 2], [x, y - s // 4], [x + s // 2, y - s // 2], [x + s, y]], np.int32)
                cv2.fillPoly(out, [pts], (180, 105, 255), cv2.LINE_AA)
                cv2.circle(out, (x - s // 2, y - s // 3), s // 2, (180, 105, 255), -1, cv2.LINE_AA)
                cv2.circle(out, (x + s // 2, y - s // 3), s // 2, (180, 105, 255), -1, cv2.LINE_AA)
            elif p["kind"] == "confetti":
                color = [(80, 200, 255), (255, 120, 180), (120, 255, 140), (255, 200, 80)][int(abs(p["vx"])) % 4]
                cv2.rectangle(out, (x, y), (x + 6, y + 10), color, -1)
            elif p["kind"] == "crumb":
                cv2.circle(out, (x, y), 3, (60, 140, 210), -1)
            elif p["kind"] == "z":
                cv2.putText(out, "z", (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6 + (2 - life) * 0.3, (255, 255, 255), 2, cv2.LINE_AA)

    def draw_hud(self, out, hub_state, mochi, fps):
        stats = hub_state.get("stats", {})
        x0, y0, w = 12, 12, 230
        h = 30 + 22 * len(stats) + 26
        overlay = out.copy()
        cv2.rectangle(overlay, (x0, y0), (x0 + w, y0 + h), (40, 30, 45), -1)
        cv2.addWeighted(overlay, 0.55, out, 0.45, 0, out)
        font = cv2.FONT_HERSHEY_SIMPLEX
        mood = hub_state.get("mood", "?")
        cv2.putText(out, f"Mochi: {mood}", (x0 + 10, y0 + 22), font, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
        for i, (name, value) in enumerate(stats.items()):
            yy = y0 + 40 + 22 * i
            cv2.putText(out, name[:9], (x0 + 10, yy + 9), font, 0.42, (230, 230, 230), 1, cv2.LINE_AA)
            cv2.rectangle(out, (x0 + 95, yy), (x0 + 205, yy + 10), (80, 70, 85), -1)
            cv2.rectangle(out, (x0 + 95, yy), (x0 + 95 + int(110 * value / 100), yy + 10), STAT_COLORS.get(name, (200, 200, 200)), -1)
        info = f"{mochi.mode}{' (behind you)' if mochi.depth > 0.5 else ''}"
        if mochi.recent_gesture != "None":
            info += f" | saw: {mochi.recent_gesture.replace('_', ' ')}"
        cv2.putText(out, info[:38], (x0 + 10, y0 + h - 8), font, 0.4, (200, 200, 255), 1, cv2.LINE_AA)
        if fps:
            cv2.putText(out, f"{fps:.0f} fps", (out.shape[1] - 80, 24), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

    def draw_help(self, out):
        """Help panel at the top right, out of Mochi's way."""
        H, W = out.shape[:2]
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = 0.42
        lines = [part.strip() for line in HELP for part in line.split("|")]
        width = max(cv2.getTextSize(l, font, scale, 1)[0][0] for l in lines) + 20
        x0, y0 = W - width - 12, 36
        overlay = out.copy()
        cv2.rectangle(overlay, (x0, y0), (W - 12, y0 + 20 * len(lines) + 10), (30, 25, 35), -1)
        cv2.addWeighted(overlay, 0.5, out, 0.5, 0, out)
        for i, line in enumerate(lines):
            cv2.putText(out, line, (x0 + 10, y0 + 22 + 20 * i), font, scale, (255, 255, 255), 1, cv2.LINE_AA)

    def draw_debug(self, out, seen):
        if seen.person_mask is not None:
            m = (seen.person_mask > 0.5).astype(np.uint8)
            contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(out, contours, -1, (0, 255, 0), 2)
        for th in seen.things:
            x1, y1, x2, y2 = map(int, th.box)
            cv2.rectangle(out, (x1, y1), (x2, y2), (255, 200, 0), 2)
            cv2.putText(out, f"{th.label} {th.score:.2f}", (x1 + 4, y1 + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 200, 0), 1, cv2.LINE_AA)
        if seen.mouth:
            mx, my, opened = seen.mouth
            cv2.circle(out, (int(mx), int(my)), 8 + int(30 * opened), (0, 80, 255), 2)
            cv2.putText(out, f"mouth {opened:.2f}", (int(mx) + 12, int(my)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 80, 255), 1, cv2.LINE_AA)
        for hd in seen.hands:
            for px, py in hd.points:
                cv2.circle(out, (int(px), int(py)), 3, (0, 220, 255), -1)
            cv2.putText(out, f"{hd.gesture}{' pinch' if hd.pinching else ''}", (int(hd.palm[0]), int(hd.palm[1])), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 255), 1, cv2.LINE_AA)
