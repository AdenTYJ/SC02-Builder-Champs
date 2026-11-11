"""Exercise the Mac renderer's pixels, rather than just its window flags."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pet_app.hub import PetHub


@unittest.skipUnless(sys.platform == "darwin", "Mac renderer dependency is macOS-only")
class MacDesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from pet_app.desktop_mac import DesktopCat

        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.hub = PetHub(Path(self.directory.name))
        self.hub.update_settings({"desktop": "always", "behaviour": "sit"})
        self.open_page = mock.Mock()
        self.pet = DesktopCat(self.hub, self.open_page)
        self.pet.poll_once()
        self.pet.entering = 0
        self.pet.tick()
        self.app.processEvents()

    def tearDown(self):
        from PySide6.QtCore import QCoreApplication, QEvent

        self.pet.window.close()
        self.pet.window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def assert_transparent_render(self):
        image = self.pet.window.grab().toImage()
        for x, y in [(0, 0), (10, 10), (image.width() - 1, 0),
                     (0, image.height() - 1), (image.width() - 1, image.height() - 1)]:
            self.assertEqual(image.pixelColor(x, y).alpha(), 0)
        # An entirely invisible window would also pass a corner-only check.
        cx = image.width() // 2
        self.assertTrue(any(image.pixelColor(cx, y).alpha() == 255
                            for y in range(image.height() // 2, image.height())))

    def test_background_stays_transparent_when_shown_again_and_resized(self):
        self.assert_transparent_render()
        self.hub.update_settings({"desktop": "off"})
        self.pet.poll_once()
        self.assertFalse(self.pet.window.isVisible())
        self.hub.update_settings({"desktop": "always", "size": "large"})
        self.pet.poll_once()
        self.pet.tick()
        self.app.processEvents()
        self.assertTrue(self.pet.window.isVisible())
        self.assert_transparent_render()
        self.pet.draw_bubble("")
        self.assert_transparent_render()

    def test_click_double_click_and_control_click(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest

        point = QPoint(self.pet.width // 2, self.pet.height - 30)
        with mock.patch.object(self.hub, "act", wraps=self.hub.act) as act:
            QTest.mouseClick(self.pet.window, Qt.MouseButton.LeftButton, pos=point)
            act.assert_called_once_with("pet")
        QTest.mouseDClick(self.pet.window, Qt.MouseButton.LeftButton, pos=point)
        self.open_page.assert_called_once()
        with mock.patch.object(self.pet, "on_menu") as menu:
            QTest.mouseClick(self.pet.window, Qt.MouseButton.LeftButton,
                             Qt.KeyboardModifier.MetaModifier, pos=point)
            menu.assert_called_once()

    def test_menu_changes_behaviour_and_hides_pet(self):
        def select(label):
            menu = self.pet.build_menu()
            next(action for action in menu.actions() if action.text() == label).trigger()
            menu.deleteLater()

        select("Follow cursor")
        self.assertEqual(self.hub.settings["behaviour"], "follow")
        select("Let Mochi peek at my screen")
        self.assertTrue(self.hub.settings["peek"])
        select("Hide (until next minimize)")
        self.assertFalse(self.pet.window.isVisible())


if __name__ == "__main__":
    unittest.main()
