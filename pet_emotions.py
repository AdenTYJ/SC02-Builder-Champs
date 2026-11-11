"""Local pet simulation. Run directly for an offline interactive demo."""

import json
import math
import random
import time
from pathlib import Path

#TEST TEST IGNORE THIS

STATE_PATH = Path(__file__).resolve().parent / ".pet_state.json"
DEFAULTS = dict(energy=80.0, fullness=75.0, happiness=75.0, social=70.0, curiosity=60.0)
# Inclusive sampling bounds for each stat change, before mood modifiers.
# Negative ranges represent costs, e.g. play consumes 7–13 energy.
EFFECTS = {
    "feed": dict(fullness=(20, 30), happiness=(3, 7)),
    "play": dict(energy=(-13, -7), fullness=(-7, -3), happiness=(10, 20),
                 social=(7, 13), curiosity=(-13, -7)),
    "pet": dict(happiness=(6, 10), social=(10, 20)),
    "sleep": dict(energy=(25, 35), happiness=(1, 5)),
    "chat": dict(social=(6, 10), happiness=(1, 3), curiosity=(2, 4)),
    "celebrate": dict(happiness=(10, 20), social=(3, 7)),
}

STEP_SECONDS = 60
MAX_ABSENCE_SECONDS = 4 * 3600
MOOD_STEPS = 5
DECAY_VARIATION = (0.7, 1.3)
# Baseline losses total 30 points/hour; curiosity grows separately.
RATES = dict(energy=-7, fullness=-12, happiness=-3, social=-8, curiosity=3)
ANIMATIONS = dict(sleepy="sleep", hungry="look_for_food", quiet="sit",
                  composed="sit", playful="run_around", curious="explore", content="idle")


class PetEmotions:
    """Bounded 0–100 stats; elapsed time is measured lazily, without an LLM."""

    def __init__(self, path=STATE_PATH, clock=time.time, rng=None):
        self.path = Path(path)
        self.clock = clock
        self.rng = rng if rng is not None else random.Random()
        self._emotion = None
        self._mood_steps = 0
        self.stats = DEFAULTS.copy()
        self.updated_at = clock()
        try:
            data = json.loads(self.path.read_text())
            values = {key: float(data["stats"][key]) for key in DEFAULTS}
            timestamp = float(data["updated_at"])
            if not all(math.isfinite(v) for v in [*values.values(), timestamp]):
                raise ValueError("Non-finite pet state")
            emotion = data.get("emotion")
            mood_steps = data.get("mood_steps", 0)
            if emotion is not None and emotion not in ANIMATIONS:
                raise ValueError("Invalid mood")
            if not isinstance(mood_steps, int) or not 0 <= mood_steps < MOOD_STEPS:
                raise ValueError("Invalid mood timer")
            self._emotion = emotion
            self._mood_steps = mood_steps
            self.stats = {key: max(0, min(100, value)) for key, value in values.items()}
            self.updated_at = timestamp
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError):
            print("Could not load Mochi's saved stats; using defaults.")
        self.advance()

    def _adjust(self, key, change):
        self.stats[key] = max(0, min(100, self.stats[key] + change))

    def advance(self):
        now = self.clock()
        if now < self.updated_at:
            self.updated_at = now
        elapsed = min(MAX_ABSENCE_SECONDS, now - self.updated_at)
        steps = int(elapsed // STEP_SECONDS)
        # Keep fractional minutes; discard absence beyond the cap.
        self.updated_at = now - (elapsed - steps * STEP_SECONDS)
        for _ in range(steps):
            hungry = self.stats["fullness"] < 30
            for key, rate in RATES.items():
                change = rate * STEP_SECONDS / 3600 * self.rng.uniform(*DECAY_VARIATION)
                if key == "energy" and hungry:
                    change *= 1.5
                self._adjust(key, change)
            self._mood_steps += 1
            self._select_mood(refresh=self._mood_steps >= MOOD_STEPS)
        self._select_mood()

    def _select_mood(self, refresh=False):
        if self.stats["energy"] < 25:
            self._emotion = "sleepy"
        elif self.stats["fullness"] < 25:
            self._emotion = "hungry"
        elif refresh or self._emotion not in {"content", "quiet", "composed", "playful", "curious"}:
            s = self.stats
            weights = [3, 1 + (100 - s["social"]) / 20,
                       1 + (100 - s["happiness"]) / 20,
                       1 + 5 * s["happiness"] * s["energy"] * s["fullness"] * s["social"] / 100**4,
                       1 + 5 * s["curiosity"] / 100]
            self._emotion = self.rng.choices(
                ["content", "quiet", "composed", "playful", "curious"], weights=weights, k=1
            )[0]
        if refresh:
            self._mood_steps = 0

    def interact(self, action):
        if action not in EFFECTS:
            raise ValueError(f"Unknown interaction: {action}")
        emotion, _ = self.mood
        for key, bounds in EFFECTS[action].items():
            change = self.rng.uniform(*bounds)
            if emotion == "sleepy":
                if action == "play":
                    if key == "energy":
                        change *= 1.25
                    elif change > 0:
                        change *= 0.6
                elif action == "sleep" and key == "energy":
                    change *= 1.25
            elif emotion == "hungry":
                if action == "play" and change > 0:
                    change *= 0.7
                elif action == "feed" and change > 0:
                    change *= 1.25
            elif emotion == "playful" and action == "play" and key in {"happiness", "social"}:
                change *= 1.25
            elif emotion == "curious" and action == "play" and key == "curiosity":
                change *= 1.5
            elif emotion == "quiet" and action in {"pet", "chat"} and key == "social":
                change *= 1.25
            self._adjust(key, change)
        self._select_mood(refresh=True)
        self.save()

    @property
    def mood(self):
        self.advance()
        return self._emotion, ANIMATIONS[self._emotion]

    def describe(self):
        emotion, animation = self.mood
        stats = " | ".join(f"{key.title()}: {value:.0f}/100" for key, value in self.stats.items())
        return f"{stats}\nMood: {emotion} | Suggested animation: {animation}"

    def context(self):
        return (
            "[Local Mochi simulation state]\n" + self.describe()
            + "\nLet this subtly influence your tone. Lower energy and fullness mean less "
            "excitement and playfulness. High curiosity means gentle restlessness and "
            "occasional questions about what the user is doing. Match the selected mood: "
            "sleepy is subdued, hungry is low-key, quiet is gentle, composed is calm, "
            "playful is lively, curious is inquisitive, content is relaxed. Stay helpful "
            "and keep Mochi's personality. These are fictional pet stats, "
            "not the user's feelings. Never guilt the user about care or claim "
            "you performed an action that changes these stats.\n[End simulation state]"
        )

    def save(self):
        self.advance()
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps({"stats": self.stats, "updated_at": self.updated_at,
                                    "emotion": self._emotion, "mood_steps": self._mood_steps}, indent=2))
        temp.replace(self.path)


def handle_pet_command(pet, command):
    """Return True when a slash command was handled; reusable by chat and demo."""
    command = command.lower()
    if command == "/stats":
        print(pet.describe())
        pet.save()
        return True
    if command.startswith("/") and command[1:] in EFFECTS:
        pet.interact(command[1:])
        print(pet.describe())
        return True
    return False


if __name__ == "__main__":
    pet = PetEmotions()
    print("Mochi offline: /stats, /feed, /play, /pet, /sleep, /chat, /celebrate, /exit")
    print(pet.describe())
    try:
        while True:
            command = input("\nYou: ").strip()
            if command.lower() in {"/exit", "/quit"}:
                break
            if not handle_pet_command(pet, command):
                print("Use a command above. For AI conversation, run gemini_chat.py.")
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        pet.save()
