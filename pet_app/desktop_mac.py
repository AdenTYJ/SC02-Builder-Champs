"""macOS desktop renderer with a per-pixel transparent Qt window."""

import signal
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
        menu.addAction("Camera mode", self.hub.start_camera)
        menu.addSeparator()
        group = QActionGroup(menu)
        for value, label in [("wander", "Wander"), ("sit", "Sit"), ("follow", "Follow cursor")]:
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

    def work_bottom(self):
        return self.screen_h  # availableGeometry already leaves out the Dock and menu bar

    def draw_bubble(self, text):
        self.drawn_bubble = self.fit_text(text, self.width - 44)
        self.window.update()

    def draw_sprite(self, image, bob):
        self.image, self.bob = image, bob
        self.window.update()

    def position_window(self, x, y):
        self.window.move(x + self.screen_origin.x(), y + self.screen_origin.y())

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
