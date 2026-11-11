"""Local pet simulation. Run directly for an offline interactive demo."""

import json
import math
import time
from pathlib import Path

STATE_PATH = Path(__file__).resolve().parent / ".pet_state.json"
DEFAULTS = dict(energy=80.0, fullness=75.0, happiness=75.0, social=70.0, curiosity=60.0)
EFFECTS = {
    "feed": dict(fullness=25, happiness=5),
    "play": dict(energy=-10, fullness=-5, happiness=15, social=10, curiosity=-10),
    "pet": dict(happiness=8, social=15),
    "sleep": dict(energy=30, happiness=3),
    "chat": dict(social=8, happiness=2, curiosity=3),
    "celebrate": dict(happiness=15, social=5),
}


class PetEmotions:
    """Bounded 0–100 stats; elapsed time is measured lazily, without an LLM."""

    def __init__(self, path=STATE_PATH, clock=time.time):
        self.path = Path(path)
        self.clock = clock
        self.stats = DEFAULTS.copy()
        self.updated_at = clock()
        try:
            data = json.loads(self.path.read_text())
            values = {key: float(data["stats"][key]) for key in DEFAULTS}
            timestamp = float(data["updated_at"])
            if not all(math.isfinite(v) for v in [*values.values(), timestamp]):
                raise ValueError("Non-finite pet state")
            self.stats = {key: max(0, min(100, value)) for key, value in values.items()}
            self.updated_at = timestamp
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError):
            print("Could not load Mochi's saved stats; using defaults.")
        self.advance()

    def advance(self):
        now = self.clock()
        # Cap absence effects at four hours: no punishment for days away.
        hours = min(4, max(0, (now - self.updated_at) / 3600))
        rates = dict(energy=-3, fullness=-5, happiness=-1, social=-4, curiosity=3)
        for key, rate in rates.items():
            self.stats[key] = max(0, min(100, self.stats[key] + rate * hours))
        self.updated_at = now

    def interact(self, action):
        if action not in EFFECTS:
            raise ValueError(f"Unknown interaction: {action}")
        self.advance()
        for key, change in EFFECTS[action].items():
            self.stats[key] = max(0, min(100, self.stats[key] + change))
        self.save()

    @property
    def mood(self):
        self.advance()
        if self.stats["energy"] < 25:
            return "sleepy", "sleep"
        if self.stats["fullness"] < 25:
            return "hungry", "look_for_food"
        if self.stats["social"] < 25:
            return "quiet", "sit"
        if self.stats["happiness"] < 35:
            return "composed", "sit"
        if self.stats["happiness"] >= 80 and self.stats["energy"] >= 50:
            return "playful", "play"
        if self.stats["curiosity"] >= 70:
            return "curious", "explore"
        return "content", "idle"

    def describe(self):
        emotion, animation = self.mood
        stats = " | ".join(f"{key.title()}: {value:.0f}/100" for key, value in self.stats.items())
        return f"{stats}\nMood: {emotion} | Suggested animation: {animation}"

    def context(self):
        return (
            "[Local Mochi simulation state]\n" + self.describe()
            + "\nLet this subtly influence your tone. These are fictional pet stats, "
            "not the user's feelings. Never guilt the user about care or claim "
            "you performed an action that changes these stats.\n[End simulation state]"
        )

    def save(self):
        self.advance()
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps({"stats": self.stats, "updated_at": self.updated_at}, indent=2))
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
