import tempfile
import json
import random
from unittest.mock import Mock
import unittest
from pathlib import Path

from pet_emotions import PetEmotions, EFFECTS


class PetEmotionsTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "pet.json"
        self.now = 1000.0
        self.pet = PetEmotions(self.path, clock=lambda: self.now, rng=random.Random(42))

    def test_time_decay_is_applied_once_and_absence_is_capped(self):
        self.now += 24 * 3600
        self.pet.advance()
        self.assertTrue(12.6 <= self.pet.stats["fullness"] <= 41.4)
        before = self.pet.stats.copy()
        state = self.pet.rng.getstate()
        self.pet.advance()
        self.assertEqual(self.pet.stats, before)
        self.assertEqual(self.pet.rng.getstate(), state)

    def test_interactions_are_bounded_and_persisted(self):
        for _ in range(20):
            self.pet.interact("play")
        self.assertEqual(self.pet.stats["energy"], 0)
        self.assertEqual(self.pet.stats["happiness"], 100)
        restored = PetEmotions(self.path, clock=lambda: self.now, rng=random.Random(42))
        self.assertEqual(restored.stats, self.pet.stats)
        self.assertEqual(restored.mood, ("sleepy", "sleep"))

    def test_partial_minutes_survive_reads_and_reload(self):
        original = self.pet.stats.copy()
        self.now += 40
        self.pet.save()
        self.assertEqual(self.pet.stats, original)
        self.pet = PetEmotions(self.path, clock=lambda: self.now, rng=random.Random(42))
        self.now += 20
        self.pet.advance()
        self.assertLess(self.pet.stats["fullness"], original["fullness"])
        after = self.pet.stats.copy()
        self.pet.advance()
        self.assertEqual(after, self.pet.stats)

    def test_reads_do_not_reroll_mood(self):
        before = self.pet.rng.getstate()
        mood = self.pet.mood
        self.pet.describe()
        self.pet.context()
        self.assertEqual(self.pet.mood, mood)
        self.assertEqual(before, self.pet.rng.getstate())
        self.now += 300
        self.pet.advance()
        self.assertNotEqual(before, self.pet.rng.getstate())
        self.assertEqual(self.pet._mood_steps, 0)

    def test_polling_frequency_does_not_change_simulation(self):
        other = PetEmotions(self.path, clock=lambda: self.now, rng=random.Random(42))
        for _ in range(60):
            self.now += 10
            self.pet.advance()
        other.advance()
        self.assertEqual(self.pet.stats, other.stats)
        self.assertEqual(self.pet.mood, other.mood)
        self.assertEqual(self.pet.rng.getstate(), other.rng.getstate())

    def test_hunger_increases_energy_loss_and_urgent_priority(self):
        rng = Mock()
        rng.uniform.return_value = 1
        rng.choices.return_value = ["content"]
        self.pet.rng = rng
        self.pet.stats.update(energy=60, fullness=29)
        self.now += 60
        self.pet.advance()
        self.assertAlmostEqual(self.pet.stats["energy"], 60 - 7 / 60 * 1.5)
        self.pet.stats.update(energy=20, fullness=10)
        self.assertEqual(self.pet.mood, ("sleepy", "sleep"))
        self.pet.stats["energy"] = 50
        self.assertEqual(self.pet.mood, ("hungry", "look_for_food"))

    def test_mood_weights_follow_stats(self):
        self.pet.rng = Mock()
        self.pet.rng.choices.return_value = ["curious"]
        self.pet.stats.update(energy=100, fullness=100, happiness=100, social=100, curiosity=100)
        self.pet._select_mood(refresh=True)
        self.assertEqual(self.pet.rng.choices.call_args.kwargs["weights"], [3, 1, 1, 6, 6])
        self.assertEqual(self.pet.mood, ("curious", "explore"))

    def test_action_mood_modifiers(self):
        cases = [
            ("sleepy", "play", "energy", 20, -12.5),
            ("sleepy", "play", "happiness", 40, 9),
            ("sleepy", "sleep", "energy", 20, 37.5),
            ("hungry", "play", "happiness", 40, 10.5),
            ("hungry", "feed", "fullness", 20, 31.25),
            ("playful", "play", "happiness", 40, 18.75),
            ("curious", "play", "curiosity", 40, -15),
            ("quiet", "pet", "social", 40, 18.75),
            ("quiet", "chat", "social", 40, 10),
        ]
        for emotion, action, key, initial, change in cases:
            with self.subTest(emotion=emotion, action=action, key=key):
                self.pet.stats.update(energy=60, fullness=60, happiness=40, social=40, curiosity=40)
                if emotion == "sleepy":
                    self.pet.stats["energy"] = 20
                elif emotion == "hungry":
                    self.pet.stats["fullness"] = 20
                self.pet.stats[key] = initial
                self.pet._emotion = emotion
                self.pet.rng = Mock()
                self.pet.rng.uniform.side_effect = lambda low, high: (low + high) / 2
                self.pet.rng.choices.return_value = ["content"]
                self.pet.interact(action)
                self.assertAlmostEqual(self.pet.stats[key], initial + change)

    def test_action_random_range_and_direction(self):
        changes = []
        for seed in range(10):
            self.pet.stats.update(energy=60, fullness=60, happiness=40, social=40, curiosity=40)
            self.pet._emotion = "content"
            self.pet.rng = random.Random(seed)
            self.pet.interact("play")
            changes.append(self.pet.stats["happiness"] - 40)
            self.assertTrue(10 <= changes[-1] <= 20)
            self.assertTrue(47 <= self.pet.stats["energy"] <= 53)
        self.assertGreater(len(set(changes)), 1)

    def test_one_hour_baseline_loses_thirty_points_combined(self):
        self.pet.rng = Mock()
        self.pet.rng.uniform.return_value = 1
        self.pet.rng.choices.return_value = ["content"]
        before = self.pet.stats.copy()
        self.now += 3600
        self.pet.advance()
        losses = sum(before[key] - self.pet.stats[key]
                     for key in ("energy", "fullness", "happiness", "social"))
        self.assertAlmostEqual(losses, 30)
        self.assertAlmostEqual(self.pet.stats["curiosity"] - before["curiosity"], 3)

    def test_all_action_ranges_sample_both_endpoints(self):
        for action, effects in EFFECTS.items():
            for endpoint in (0, 1):
                with self.subTest(action=action, endpoint=endpoint):
                    self.pet.stats = dict.fromkeys(self.pet.stats, 50.0)
                    self.pet._emotion = "content"
                    self.pet.rng = Mock()
                    self.pet.rng.uniform.side_effect = lambda low, high: (low, high)[endpoint]
                    self.pet.rng.choices.return_value = ["content"]
                    self.pet.interact(action)
                    for key, bounds in effects.items():
                        self.assertEqual(self.pet.stats[key], 50 + bounds[endpoint])

    def test_old_save_and_mood_metadata(self):
        self.path.write_text(json.dumps({"stats": self.pet.stats, "updated_at": self.now}))
        restored = PetEmotions(self.path, clock=lambda: self.now, rng=random.Random(1))
        restored.save()
        again = PetEmotions(self.path, clock=lambda: self.now, rng=random.Random(99))
        self.assertEqual(restored.mood, again.mood)
        self.assertEqual(restored.stats, again.stats)

    def test_invalid_state_recovers(self):
        self.path.write_text('{"stats": null}')
        restored = PetEmotions(self.path, clock=lambda: self.now, rng=random.Random(42))
        self.assertEqual(restored.stats["energy"], 80)

    def test_unknown_action_cannot_mutate_stats(self):
        before = self.pet.stats.copy()
        with self.assertRaises(ValueError):
            self.pet.interact("execute_code")
        self.assertEqual(before, self.pet.stats)


if __name__ == "__main__":
    unittest.main()
