"""macOS desktop renderer with a per-pixel transparent Qt window."""

import signal
import random
import time
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QActionGroup, QColor, QCursor, QFont, QFontMetrics, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from pet_app.desktop_common import DesktopBehaviour, MAX_LINES, TICK_MS
from pet_app.hub import SPRITES


def mouse_position(event):
    point = event.globalPosition()
    return SimpleNamespace(x_root=point.x(), y_root=point.y())


class PetWindow(QWidget):
    def __init__(self, pet):
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.pet = pet
        self.setWindowTitle("Mochi")
        # The backing store itself must have alpha; making only the native
        # window transparent leaves an opaque rectangle with Tk's Mac canvas.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)

    def paintEvent(self, event):
        pet = self.pet
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if pet.image is not None:
            painter.drawPixmap(round((pet.width - pet.image.width()) / 2),
                               round(pet.height - 4 + pet.bob - pet.image.height()), pet.image)
        text = pet.drawn_bubble
        if not text:
            return
        painter.setFont(pet.font)
        metrics = QFontMetrics(pet.font)
        lines = [metrics.elidedText(line, Qt.TextElideMode.ElideRight, pet.width - 44)
                 for line in text.splitlines()]
        text_h = len(lines) * pet.line_h
        text_w = max(metrics.horizontalAdvance(line) for line in lines)
        cx = pet.width / 2
        bottom = pet.bubble_h - 34
        box = QRectF(cx - text_w / 2 - 12, bottom - text_h - 6, text_w + 24, text_h + 12)
        painter.setPen(QPen(QColor("#4a3a60"), 2))
        painter.setBrush(QColor("white"))
        painter.drawRoundedRect(box, 12, 12)
        painter.drawEllipse(QRectF(cx - 14, bottom + 11, 11, 11))
        painter.drawEllipse(QRectF(cx - 22, bottom + 25, 7, 7))
        painter.setPen(QColor("#2f2340"))
        for i, line in enumerate(lines):
            painter.drawText(QPointF(cx - metrics.horizontalAdvance(line) / 2,
                                    bottom - text_h + metrics.ascent() + i * pet.line_h), line)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton or (
            event.button() == Qt.MouseButton.LeftButton
            # Qt maps the physical Control key to MetaModifier on macOS.
            and event.modifiers() & Qt.KeyboardModifier.MetaModifier
        ):
            self.pet.on_menu(event.globalPosition().toPoint())
        elif event.button() == Qt.MouseButton.LeftButton:
            self.pet.on_press(mouse_position(event))

    def mouseMoveEvent(self, event):
        self.pet.on_drag(mouse_position(event))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pet.on_release(mouse_position(event))

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pet.drag = None
            self.pet.open_page()

    def enterEvent(self, event):
        self.pet.hovering = True

    def leaveEvent(self, event):
        self.pet.hovering = False


class BallWindow(QWidget):
    def __init__(self, pet):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.pet = pet
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.original_image = QPixmap(str(Path(__file__).resolve().parent / "assets" / "Angry meow moew.png"))
        if self.original_image.isNull():
            raise ValueError("Could not load ADHD mode face image")
        self.set_scale(5 / 6)
        self.resize(self.image.size())

    def set_scale(self, scale):
        self.image = self.original_image.scaled(round(self.original_image.width() * scale),
                                                round(self.original_image.height() * scale),
                                                Qt.AspectRatioMode.KeepAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation)
        self.resize(self.image.size())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawPixmap(self.rect(), self.image)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pet.on_ball_click()


class WarningWindow(QWidget):
    def __init__(self, screen_geometry):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.screen_rect = screen_geometry
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setGeometry(self.screen_rect)
        self.mode = "warning"
        self.grass_background = QPixmap(str(Path(__file__).resolve().parent / "assets" / "grass_field.png"))
        if self.grass_background.isNull():
            raise ValueError("Could not load ADHD mode grass background")
        self.rain_background = QPixmap(str(Path(__file__).resolve().parent / "assets" / "raining_grass_field.png"))
        if self.rain_background.isNull():
            raise ValueError("Could not load ADHD mode raining background")
        self.glitch_image = QPixmap(str(Path(__file__).resolve().parent / "assets" / "glitch_screen.png"))
        if self.glitch_image.isNull():
            raise ValueError("Could not load ADHD mode glitch image")

    def paintEvent(self, event):
        painter = QPainter(self)
        if self.mode == "glitch":
            painter.drawPixmap(self.rect(), self.glitch_image)
            return
        if self.mode == "background":
            painter.drawPixmap(self.rect(), self.grass_background)
            return
        if self.mode == "rain":
            painter.drawPixmap(self.rect(), self.rain_background)
            return
        painter.fillRect(self.rect(), QColor("#b00016"))
        painter.fillRect(0, 0, self.width(), 105, QColor("#171717"))
        painter.fillRect(0, 0, self.width(), 12, QColor("#ffd43b"))
        painter.fillRect(0, 93, self.width(), 12, QColor("#ffd43b"))
        painter.setPen(QColor("#ffd43b"))
        painter.setFont(QFont("Helvetica", 26, QFont.Weight.Bold))
        painter.drawText(self.rect().adjusted(0, 0, 0, -self.height() + 105), Qt.AlignmentFlag.AlignCenter,
                         "⚠  SYSTEM WARNING  ⚠")
        painter.setPen(QColor("white"))
        painter.setFont(QFont("Helvetica", 68, QFont.Weight.Black))
        headline = QRectF(0, self.height() / 2 - 110, self.width(), 130)
        painter.drawText(headline, Qt.AlignmentFlag.AlignCenter, "ANGRY MEOW MOEW IS HERE")
        painter.setFont(QFont("Helvetica", 36, QFont.Weight.Bold))
        instruction = QRectF(0, self.height() / 2 + 25, self.width(), 100)
        painter.drawText(instruction, Qt.AlignmentFlag.AlignCenter,
                         "CLICK THE ANGRY MEOW MOEWS TO GET RID OF THEM")


class CatEmojiWindow(QWidget):
    def __init__(self, pet):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.pet = pet
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.resize(70, 70)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setFont(QFont("Apple Color Emoji", 46))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "🐱")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pet.dismiss_cat_emoji(self)


class WanderPromptWindow(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.resize(510, 100)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#17120c"), 2))
        painter.setBrush(QColor("#fff4c2"))
        painter.drawRoundedRect(QRectF(3, 3, 434, 94), 12, 12)
        painter.setPen(QColor("#231b13"))
        painter.setFont(QFont("Helvetica", 16, QFont.Weight.Bold))
        painter.drawText(QRectF(0, 0, 440, 100), Qt.AlignmentFlag.AlignCenter,
                         "Lock in, no youtube lil bro")


class FallingCatImageWindow(QWidget):
    def __init__(self, pet, scale):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.pet = pet
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        original = QPixmap(str(Path(__file__).resolve().parent / "assets" / "Angry meow moew.png"))
        self.image = original.scaled(round(original.width() * scale), round(original.height() * scale),
                                     Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
        self.resize(self.image.size())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawPixmap(self.rect(), self.image)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pet.dismiss_raining_cat_image(self)


class DesktopCat(DesktopBehaviour):
    def __init__(self, hub, open_page):
        self.app = QApplication.instance() or QApplication([])
        self.app.setQuitOnLastWindowClosed(False)
        self.hub = hub
        self.open_page = open_page
        self.state = hub.state()
        self.images = {}
        self.font = QFont("Helvetica")
        self.font.setPixelSize(14)
        self.font.setBold(True)
        self.line_h = QFontMetrics(self.font).lineSpacing()
        self.bubble_h = MAX_LINES * self.line_h + 52
        self.sprite_h = self.load_image("happy", "right").height()
        self.width = 240
        self.height = self.bubble_h + self.sprite_h + 24
        screen = self.app.primaryScreen().availableGeometry()
        self.screen_w, self.screen_h = screen.width(), screen.height()
        self.screen_origin = screen.topLeft()
        self.x = float(self.screen_w - self.width - 60)
        self.y = float(self.screen_h - self.height - 50)
        self.init_motion()
        self.image = None
        self.bob = 0
        self.drawn_bubble = ""
        self.window = PetWindow(self)
        self.ball_window = BallWindow(self)
        self.cat_emoji_windows = []
        self.raining_cat_windows = []
        self.warning_window = WarningWindow(self.app.primaryScreen().geometry())
        self.wander_prompt_window = WanderPromptWindow()
        self.wander_prompt_animation = 0
        self.window.resize(self.width, self.height)
        self.position_window(int(self.x), int(self.y))
        self.call_later(100, self.poll)
        self.call_later(TICK_MS, self.tick)

    def load_image(self, emotion, facing):
        size = self.state["settings"]["size"]
        cat = self.state["settings"]["cat"]
        key = (cat, emotion, facing, size)
        if key not in self.images:
            folder = SPRITES / cat / ("small" if size == "small" else "")
            name = f"{emotion}_left.png" if facing == "left" and size == "small" else f"{emotion}.png"
            image = QPixmap(str(folder / name))
            if image.isNull():
                raise ValueError(f"Could not load Mochi sprite: {folder / name}")
            self.images[key] = image
        return self.images[key]

    def resize_for_size(self):
        height = self.load_image("happy", "right").height()
        if height != self.sprite_h:
            self.sprite_h = height
            self.height = self.bubble_h + height + 24
            self.window.resize(self.width, self.height)

    def on_menu(self, position):
        self.drag = None
        menu = self.build_menu()
        menu.exec(position)
        menu.deleteLater()

    def build_menu(self):
        self.state = self.hub.state()
        menu = QMenu(self.window)
        menu.addAction("Open Mochi page", self.open_page)
        menu.addSeparator()
        group = QActionGroup(menu)
        for value, label in [("wander", "Wander"), ("sit", "Sit"), ("follow", "Follow cursor"), ("adhd", "ADHD mode")]:
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self.state["settings"]["behaviour"] == value)
            group.addAction(action)
            action.triggered.connect(lambda checked=False, v=value: self.hub.update_settings({"behaviour": v}))
        menu.addSeparator()
        peek = menu.addAction("Let Mochi peek at my screen")
        peek.setCheckable(True)
        peek.setChecked(self.state["settings"]["peek"])
        peek.triggered.connect(lambda checked: self.hub.update_settings({"peek": checked}))
        menu.addAction("Peek now", lambda: self.start_peek(force=True))
        menu.addSeparator()
        for value in ["feed", "play", "pet", "sleep", "celebrate"]:
            action = menu.addAction(value.title())
            action.triggered.connect(lambda checked=False, v=value: self.do_action(v))
        menu.addSeparator()
        menu.addAction("Hide (until next minimize)", self.hide_for_now)
        menu.addAction("Quit Mochi", self.quit)
        return menu

    def measure_text(self, text):
        return QFontMetrics(self.font).horizontalAdvance(text)

    def call_later(self, milliseconds, callback):
        QTimer.singleShot(milliseconds, self.window, callback)

    def show_window(self):
        self.window.show()

    def hide_window(self):
        self.window.hide()

    def pointer_xy(self):
        point = QCursor.pos() - self.screen_origin
        return point.x(), point.y()

    def draw_bubble(self, text):
        self.drawn_bubble = self.fit_text(text, self.width - 44)
        self.window.update()

    def draw_sprite(self, image, bob):
        self.image, self.bob = image, bob
        self.window.update()

    def position_window(self, x, y):
        self.window.move(x + self.screen_origin.x(), y + self.screen_origin.y())

    def show_ball(self):
        self.ball_window.set_scale(random.randint(5, 10) / 6)
        x = random.randint(0, max(0, self.screen_w - self.ball_window.width()))
        y = random.randint(0, max(0, self.screen_h - self.ball_window.height()))
        self.ball_window.move(x + self.screen_origin.x(), y + self.screen_origin.y())
        self.ball_window.show()

    def hide_ball(self):
        self.ball_window.hide()

    def show_cat_emoji(self):
        popup = CatEmojiWindow(self)
        x = random.randint(0, max(0, self.screen_w - popup.width()))
        y = random.randint(0, max(0, self.screen_h - popup.height()))
        popup.move(x + self.screen_origin.x(), y + self.screen_origin.y())
        self.cat_emoji_windows.append(popup)
        popup.show()
        QTimer.singleShot(2000, lambda p=popup: self.dismiss_cat_emoji(p))

    def dismiss_cat_emoji(self, popup):
        if popup not in self.cat_emoji_windows:
            return
        self.cat_emoji_windows.remove(popup)
        popup.close()
        popup.deleteLater()

    def show_raining_cat_image(self):
        popup = FallingCatImageWindow(self, random.randint(5, 10) / 6)
        x = random.randint(0, max(0, self.screen_w - popup.width()))
        y = -popup.height()
        popup.move(x + self.screen_origin.x(), y + self.screen_origin.y())
        self.raining_cat_windows.append(popup)
        popup.show()
        fall_y = [y]

        def fall():
            if popup not in self.raining_cat_windows:
                return
            fall_y[0] += 16
            if fall_y[0] >= self.screen_h:
                self.dismiss_raining_cat_image(popup)
                return
            popup.move(x + self.screen_origin.x(), fall_y[0] + self.screen_origin.y())
            QTimer.singleShot(30, fall)

        QTimer.singleShot(30, fall)

    def dismiss_raining_cat_image(self, popup):
        if popup not in self.raining_cat_windows:
            return
        self.raining_cat_windows.remove(popup)
        popup.close()
        popup.deleteLater()

    def clear_raining_cat_images(self):
        for popup in self.raining_cat_windows[:]:
            self.dismiss_raining_cat_image(popup)

    def clear_cat_emojis(self):
        for popup in self.cat_emoji_windows:
            popup.close()
            popup.deleteLater()
        self.cat_emoji_windows.clear()

    def show_warning(self):
        self.warning_window.mode = "warning"
        self.warning_window.update()
        self.warning_window.showFullScreen()
        self.warning_window.raise_()

    def hide_warning(self):
        self.warning_window.hide()

    def show_background(self):
        self.warning_window.mode = "background"
        self.warning_window.update()
        self.warning_window.showFullScreen()
        self.warning_window.raise_()
        self.window.raise_()

    def show_rain_background(self):
        self.warning_window.mode = "rain"
        self.warning_window.update()
        self.warning_window.showFullScreen()
        self.warning_window.raise_()
        self.window.raise_()

    def hide_background(self):
        self.warning_window.hide()

    def show_wander_prompt(self):
        x_final = max(0, int(self.x - 451))
        cat_center_y = self.y + self.height - self.sprite_h / 2
        y = max(20, min(self.screen_h - 120, int(cat_center_y - 50)))
        self.wander_prompt_animation += 1
        animation = self.wander_prompt_animation
        start_x = x_final - self.box_pull_distance
        x = [start_x]
        self.wander_prompt_window.move(int(round(x[0])) + self.screen_origin.x(), y + self.screen_origin.y())
        self.wander_prompt_window.show()
        self.wander_prompt_window.raise_()
        self.window.raise_()

        def slide_out():
            if animation != self.wander_prompt_animation or not self.wander_prompt_window.isVisible():
                return
            progress = min(1.0, max(0.0, (time.time() - self.box_pull_started) / self.box_pull_seconds))
            x[0] = start_x + (x_final - start_x) * progress
            self.wander_prompt_window.move(int(round(x[0])) + self.screen_origin.x(), y + self.screen_origin.y())
            if progress < 1:
                QTimer.singleShot(30, slide_out)

        QTimer.singleShot(0, slide_out)

    def hide_wander_prompt(self):
        self.wander_prompt_animation += 1
        self.wander_prompt_window.hide()

    def show_glitch(self):
        self.warning_window.mode = "glitch"
        self.warning_window.update()
        self.warning_window.showFullScreen()
        self.warning_window.raise_()

    def hide_glitch(self):
        self.warning_window.hide()

    def quit(self):
        self.window.close()
        self.app.quit()

    def run(self):
        previous = signal.signal(signal.SIGINT, lambda *_: self.quit())
        try:
            self.app.exec()
        finally:
            signal.signal(signal.SIGINT, previous)
            self.window.close()
            self.window.deleteLater()
