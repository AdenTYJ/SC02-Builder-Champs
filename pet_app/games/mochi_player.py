"""Mochi's brain when it plays games.

Gemini decides WHAT Mochi does (rush to the door, follow you, wait) and what it
says; cat_planner works out HOW (the exact jumps). Gemini is only asked when
something happens (start, gate opens, someone dies, win/lose) or every few
seconds at most, so a game costs only a handful of requests. Without a key, or
when the free limit runs out, Mochi plays with simple rules instead.
"""

import os
import random
import threading
import time

from pet_app.hub import EMOTIONS

GOALS = ["door", "follow", "wait", "plate"]
MIN_GAP = 4.0  # seconds between Gemini calls
MAX_PER_HOUR = 40

GAME_RULES = """You are now PLAYING a 2D platform game called "Ember & Cat" with the user.
There are two characters. Ember is fire: water kills Ember, and Ember's door is the ORANGE door.
Cat is water: lava kills Cat, and Cat's door is the BLUE door. Goo kills both.
The blue door is behind a gold gate that only opens while someone stands on the gold plate.
The user picks who they play, and you play the other one (you'll be told which).
In CO-OP mode each of you must reach YOUR OWN door. In RACE mode the gate is open and you both race
to the blue door; the user may have a head start.
Each time, choose ONE goal:
- "door": head for your own door (if it's behind the closed gate, you wait in front of the gate)
- "follow": go to where the user is (cheer them on, hang out)
- "wait": stay where you are (let the user catch up)
- "plate": run to the gold plate and stand on it, holding the gate open for the user
Co-op teamwork when you are the Cat: when the user stands on the plate, go through the gate to your
door. When the user is at their door and you still need the gate, ask them to hold the plate for you.
Co-op teamwork when you are Ember: the user (Cat) needs the gate, so hold the plate for them until
they reach the blue door, then go to your orange door.
Reply with a very short in-character line (max 12 words) for your thought bubble, and the
emotion picture that fits: one of angry, happy, sad, stern, stressed, reassuring, scared, fearful.
Be playful and competitive in race mode, helpful and encouraging in co-op mode."""

FALLBACK_LINES = {
    "start": ["Let's gooo!", "Ready lah!", "Mochi is ready to play!"],
    "gate_open": ["Gate's open, I'm coming!", "Thank you! Going through!"],
    "gate_closed": ["Hey, the gate closed!", "Open the gate pls..."],
    "death": ["Walao, again!", "Oops... try again!", "That was your fault ah"],
    "win": ["We did it!!", "Teamwork makes the dream work!", "Ez game!"],
    "lose": ["Hehe, I win!", "Too slow lah!", "Mochi is the champion!"],
    "tick": ["Hmm...", "Almost there!", "Come on come on!"],
    "you_at_gate": ["I'll hold the gate for you!", "Wait ah, I open it for you!", "On my way to the plate!"],
    "you_at_door": ["Can you hold the plate for me?", "Help, I need the gate open!", "Go back to the gold plate pls!"],
    "you_home": ["Yay you made it! My turn!", "Nice one! Going to my door now"],
}

# Co-op moves that always make sense, whatever Gemini picks (Gemini still chooses the words).
# As the Cat ("water") Mochi needs the gate; as Ember ("fire") Mochi holds the gate for you.
TEAMWORK = {
    "water": {"gate_open": "door", "you_at_gate": "plate", "you_at_door": "door"},
    "fire": {"start": "plate", "you_at_gate": "plate", "you_home": "door"},
}


def teamwork_goal(event, mode, me):
    return TEAMWORK.get(me, TEAMWORK["water"]).get(event) if mode == "coop" else None


class GameBrain:
    def __init__(self, hub, clock=time.time):
        self.hub = hub
        self.clock = clock
        self.lock = threading.Lock()
        self.calls = []
        self.cooling_until = 0.0
        self.last_reward = 0.0

    # ---------- helpers ----------
    def can_call(self):
        now = self.clock()
        self.calls = [t for t in self.calls if now - t < 3600]
        if not os.getenv("GEMINI_API_KEY") or now < self.cooling_until:
            return False
        if self.calls and now - self.calls[-1] < MIN_GAP:
            return False
        return len(self.calls) < MAX_PER_HOUR

    @staticmethod
    def describe(obs, event, mode, deaths, me="water"):
        """A short text picture of the game for Gemini (no huge grid)."""
        t = obs.get("tile", 32)
        cell = lambda p: (int((p["x"] + p["w"] / 2) // t), int((p["y"] + p["h"] - 1) // t)) if p else None
        cat, you = cell(obs.get("cat")), cell(obs.get("player"))
        door = obs.get("catDoor") or {}
        event = {"you_at_gate": "the user is waiting at the gate and wants you to open it",
                 "you_at_door": "the user is at their own door, but you still need the gate opened",
                 "you_home": "the user just reached their own door",
                 "gate_open": "the user is standing on the plate, so the gate is open for you"}.get(event, event)
        mine, theirs = ("Ember (fire, orange door)", "Cat") if me == "fire" else ("Cat (water, blue door)", "Ember")
        return (f"You are playing {mine}; the user is {theirs}.\n"
                f"Event: {event}. Mode: {mode}. Deaths so far: {deaths}. Gate open: {bool(obs.get('gateOpen'))}.\n"
                f"Your tile column,row: {cat}. User tile: {you}. Your door tile: ({door.get('c')}, {door.get('r')}). "
                f"Gold plate tile: ({(obs.get('plate') or {}).get('c')}, {(obs.get('plate') or {}).get('r')}).")

    def fallback(self, event, mode, obs, me="water"):
        if event in ("win", "lose"):
            goal = "wait"
        elif teamwork_goal(event, mode, me):
            goal = teamwork_goal(event, mode, me)
        elif event == "tick":
            goal = None  # routine check-in: keep doing whatever Mochi (or Gemini) chose
        else:
            goal = "door"
        emotion = {"win": "happy", "lose": "happy" if mode == "race" else "sad", "death": "stressed",
                   "gate_closed": "stern", "start": "happy", "you_at_gate": "happy",
                   "you_at_door": "stressed", "you_home": "happy"}.get(event, "reassuring")
        return dict(goal=goal, say=random.choice(FALLBACK_LINES.get(event, FALLBACK_LINES["tick"])), emotion=emotion, ai=False)

    # ---------- main ----------
    def think(self, event, obs, mode="coop", deaths=0, me=None):
        """Decide Mochi's next goal. Returns {goal, say, emotion, ai}; goal None means keep going.
        me: the character Mochi plays, "water" (Cat) or "fire" (Ember)."""
        me = me if me in ("fire", "water") else obs.get("me", "water")
        if event in ("win", "lose") and self.clock() - self.last_reward > 60:
            self.last_reward = self.clock()
            try:
                self.hub.act("play")  # playing games makes Mochi happy
            except Exception:
                pass
        with self.lock:
            if not self.can_call():
                return self.fallback(event, mode, obs, me)
            self.calls.append(self.clock())
        try:
            out = self.ask_gemini(event, obs, mode, deaths, me)
            if teamwork_goal(event, mode, me):
                out["goal"] = teamwork_goal(event, mode, me)
            return out
        except Exception as exc:  # quota, network, bad reply: just play on
            if "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc):
                self.cooling_until = self.clock() + 600
            out = self.fallback(event, mode, obs, me)
            out["error"] = str(exc)[:200]
            return out

    def ask_gemini(self, event, obs, mode, deaths, me="water"):
        import json

        from google.genai import types
        from gemini_chat import SYSTEM_INSTRUCTIONS

        client = self.hub.gemini_client(os.getenv("GEMINI_API_KEY"))
        prompt = f"{self.hub.pet().context()}\n\n{self.describe(obs, event, mode, deaths, me)}\nWhat do you do?"
        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash"),
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTIONS + "\n\n" + GAME_RULES,
                response_mime_type="application/json",
                response_schema={
                    "type": "OBJECT",
                    "properties": {
                        "goal": {"type": "STRING", "enum": GOALS},
                        "say": {"type": "STRING"},
                        "emotion": {"type": "STRING", "enum": EMOTIONS},
                    },
                    "required": ["goal", "say", "emotion"],
                },
            ),
        )
        data = json.loads(response.text)
        goal = data.get("goal") if data.get("goal") in GOALS else "door"
        emotion = data.get("emotion") if data.get("emotion") in EMOTIONS else "reassuring"
        say = " ".join(str(data.get("say", "")).split())[:80] or "Mrrp!"
        return dict(goal=goal, say=say, emotion=emotion, ai=True)
