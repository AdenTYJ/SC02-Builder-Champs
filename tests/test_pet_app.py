import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pet_app.hub import EMOTIONS, PetHub, emotion_for


class PetHubTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.now = 1000.0
        self.hub = PetHub(Path(self.directory.name), clock=lambda: self.now)

    def test_every_mood_maps_to_a_real_picture(self):
        stats = dict(energy=50, fullness=50, happiness=50, social=50, curiosity=50)
        for mood in ["playful", "content", "curious", "hungry", "sleepy", "quiet", "subdued"]:
            self.assertIn(emotion_for(mood, stats), EMOTIONS)
        self.assertEqual(emotion_for("hungry", {**stats, "fullness": 5}), "angry")

    def test_sprites_exist_for_every_cat(self):
        self.assertTrue(self.hub.cats())
        for cat in self.hub.cats():
            state = self.hub.update_settings({"cat": cat})
            self.assertEqual(state["settings"]["cat"], cat)

    def test_desktop_cat_appears_when_page_is_hidden(self):
        self.now += 10
        self.assertTrue(self.hub.desktop_visible())  # page never opened
        self.hub.presence(True)
        self.assertFalse(self.hub.desktop_visible())
        self.hub.presence(False)  # page minimized
        self.assertTrue(self.hub.desktop_visible())
        self.hub.snooze_desktop()
        self.assertFalse(self.hub.desktop_visible())
        self.hub.presence(True)
        self.hub.presence(False)
        self.assertTrue(self.hub.desktop_visible())
        self.hub.presence(True)
        self.now += 30  # page closed without saying goodbye
        self.assertTrue(self.hub.desktop_visible())

    def test_bad_settings_and_actions_are_rejected(self):
        before = dict(self.hub.settings)
        self.hub.update_settings({"cat": "../../etc", "behaviour": "fly", "size": "huge"})
        self.assertEqual(before, self.hub.settings)
        with self.assertRaises(ValueError):
            self.hub.act("execute_code")

    def test_action_shows_reaction_then_mood(self):
        state = self.hub.act("feed")
        self.assertEqual(state["emotion"], "happy")
        self.assertGreater(state["stats"]["fullness"], 75)  # feeding is random now, but always helps

    def test_offline_chat_still_counts_as_chatting(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            social = self.hub.state()["stats"]["social"]
            self.assertTrue(self.hub.send_chat("hi"))
            self.assertGreater(self.hub.state()["stats"]["social"], social)

    def test_peek_settings_are_validated(self):
        self.hub.update_settings({"peek": "yes", "peek_minutes": 7})
        self.assertFalse(self.hub.settings["peek"])
        self.assertEqual(self.hub.settings["peek_minutes"], 3)
        self.hub.update_settings({"peek": True, "peek_minutes": 10})
        self.assertTrue(self.hub.settings["peek"])
        self.assertEqual(self.hub.settings["peek_minutes"], 10)

    def test_peek_needs_key_and_permission(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}):
            self.assertFalse(self.hub.can_peek())  # off by default
            self.hub.update_settings({"peek": True})
            self.assertTrue(self.hub.can_peek())
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            self.assertFalse(self.hub.can_peek())

    def test_peek_comment_is_short_and_reaches_state(self):
        reply = mock.Mock(text='"Ooh, so many tabs open, are you even studying right now or just vibing lah"')
        self.hub.client = mock.Mock()
        self.hub.client.models.generate_content.return_value = reply
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}):
            text = self.hub.peek_comment(b"fake-jpeg")
        self.assertLessEqual(len(text), 80)
        self.assertNotIn('"', text)
        self.assertEqual(self.hub.state()["last_peek"]["text"], text)
        sent = self.hub.client.models.generate_content.call_args.kwargs["contents"]
        self.assertIn("8 words", sent[1])


if __name__ == "__main__":
    unittest.main()
