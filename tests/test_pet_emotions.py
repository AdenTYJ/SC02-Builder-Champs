import tempfile
import unittest
from pathlib import Path

from pet_emotions import PetEmotions


class PetEmotionsTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "pet.json"
        self.now = 1000.0
        self.pet = PetEmotions(self.path, clock=lambda: self.now)

    def test_time_decay_is_applied_once_and_absence_is_capped(self):
        self.now += 24 * 3600
        self.pet.advance()
        self.assertEqual(self.pet.stats["fullness"], 55)
        self.pet.advance()
        self.assertEqual(self.pet.stats["fullness"], 55)

    def test_interactions_are_bounded_and_persisted(self):
        for _ in range(20):
            self.pet.interact("play")
        self.assertEqual(self.pet.stats["energy"], 0)
        self.assertEqual(self.pet.stats["happiness"], 100)
        restored = PetEmotions(self.path, clock=lambda: self.now)
        self.assertEqual(restored.stats, self.pet.stats)
        self.assertEqual(restored.mood, ("sleepy", "sleep"))

    def test_invalid_state_recovers(self):
        self.path.write_text('{"stats": null}')
        restored = PetEmotions(self.path, clock=lambda: self.now)
        self.assertEqual(restored.stats["energy"], 80)

    def test_unknown_action_cannot_mutate_stats(self):
        before = self.pet.stats.copy()
        with self.assertRaises(ValueError):
            self.pet.interact("execute_code")
        self.assertEqual(before, self.pet.stats)


if __name__ == "__main__":
    unittest.main()
