"""Shared state for the Mochi web page and desktop cat.

The pet stats still live in pet_emotions.PetEmotions (.pet_state.json), so the
terminal demos, the web page and the desktop cat all see the same Mochi.
"""

import json
import os
import random
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from pet_emotions import EFFECTS, PetEmotions

ROOT = Path(__file__).resolve().parents[1]
SPRITES = Path(__file__).resolve().parent / "sprites"
EMOTIONS = ["angry", "happy", "sad", "stern", "stressed", "reassuring", "scared", "fearful"]

# Which picture matches each mood from PetEmotions.mood.
MOOD_EMOTION = {
    "playful": "happy",
    "content": "reassuring",
    "curious": "scared",  # wide eyes, "ooh what's that?"
    "hungry": "stressed",
    "sleepy": "stern",  # heavy eyelids
    "quiet": "sad",
    "subdued": "sad",
}
# Short reaction right after you press a button.
REACTIONS = {
    "feed": "happy",
    "play": "happy",
    "pet": "reassuring",
    "sleep": "stern",
    "chat": "reassuring",
    "celebrate": "happy",
}
# Word shown in the thought bubble for each suggested animation.
BUBBLE_WORDS = {
    "sleep": "sleep... zzz",
    "look_for_food": "food...?",
    "sit": "just sitting",
    "play": "play!",
    "explore": "explore!",
    "idle": "chilling",
}
OFFLINE_REPLIES = [
    "Meow! (Add GEMINI_API_KEY to .env so I can really talk lah.)",
    "*tilts head* Mrrp?",
    "*purrs and blinks slowly at you*",
    "Meow meow. Walao, I need my API key to say more sia.",
]
DEFAULT_SETTINGS = dict(
    cat="brown",
    behaviour="wander",  # wander | sit | follow | adhd
    desktop="auto",  # auto (when page is minimized) | always | off
    size="small",  # small | large
    background_type=None,
    background_version=0,
    peek=False,  # let Mochi look at the screen and comment (sends screenshots to Gemini)
    peek_minutes=3,
)
PEEK_MINUTES = {1, 3, 5, 10}
REACTION_SECONDS = 4
PAGE_TIMEOUT = 6


def emotion_for(mood, stats):
    """Pick one of the 8 pictures from the mood (and extreme stats)."""
    if stats["fullness"] < 10:
        return "angry"  # hangry
    if stats["energy"] < 10:
        return "fearful"  # completely worn out
    return MOOD_EMOTION.get(mood, "reassuring")


class PetHub:
    def __init__(self, root=ROOT, state_path=None, clock=time.time):
        self.root = Path(root)
        self.state_path = Path(state_path) if state_path else self.root / ".pet_state.json"
        self.data_dir = self.root / ".pet_app_data"
        self.clock = clock
        self.lock = threading.RLock()
        self.chat_lock = threading.Lock()
        self.reaction = None
        self.page_visible = False
        self.last_seen = 0.0
        self.snoozed = False
        self.started = clock()
        self.client = None
        self.chat = None
        self.last_peek = None  # {"text": ..., "at": ...}
        self.youtube_event_id = 0
        self.youtube_event = None
        self.settings = DEFAULT_SETTINGS.copy()
        try:
            saved = json.loads((self.data_dir / "settings.json").read_text())
            self.settings.update({k: v for k, v in saved.items() if k in DEFAULT_SETTINGS})
        except (OSError, ValueError, AttributeError):
            pass
        if self.settings["cat"] not in self.cats():
            self.settings["cat"] = (self.cats() or ["brown"])[0]

    # ---------- helpers ----------
    def cats(self):
        return sorted(p.name for p in SPRITES.iterdir() if (p / "happy.png").is_file()) if SPRITES.is_dir() else []

    def pet(self):
        # Re-read from disk every time so the terminal scripts stay in sync.
        return PetEmotions(self.state_path, clock=self.clock)

    def save_settings(self):
        self.data_dir.mkdir(exist_ok=True)
        (self.data_dir / "settings.json").write_text(json.dumps(self.settings, indent=2))

    # ---------- state ----------
    def state(self):
        with self.lock:
            pet = self.pet()
            mood, animation = pet.mood
            emotion = emotion_for(mood, pet.stats)
            if self.reaction and self.reaction[1] > self.clock():
                emotion = self.reaction[0]
            return dict(
                stats={k: round(v, 1) for k, v in pet.stats.items()},
                mood=mood,
                animation=animation,
                bubble=BUBBLE_WORDS.get(animation, animation),
                emotion=emotion,
                settings=self.settings,
                cats=self.cats(),
                desktop_visible=self.desktop_visible(),
                gemini=bool(os.getenv("GEMINI_API_KEY")),
                last_peek=self.last_peek,
                youtube_event=self.youtube_event,
            )

    def report_youtube_visit(self, payload):
        url = str(payload.get("url", ""))[:2048]
        host = (urlparse(url).hostname or "").lower().removeprefix("www.")
        if host != "youtube.com" and not host.endswith(".youtube.com") and host != "youtu.be":
            raise ValueError("This event is not a YouTube URL.")
        with self.lock:
            self.youtube_event_id += 1
            self.youtube_event = {
                "id": self.youtube_event_id,
                "url": url,
                "title": str(payload.get("title", "YouTube"))[:200],
                "left": self._safe_int(payload.get("left")),
                "top": self._safe_int(payload.get("top")),
                "width": self._safe_int(payload.get("width")),
                "at": self.clock(),
                "close_ready": False,
                "closed": False,
            }
            return self.youtube_event

    def youtube_close_ready(self, event_id):
        with self.lock:
            if self.youtube_event and self.youtube_event["id"] == self._safe_int(event_id):
                self.youtube_event["close_ready"] = True
                return True
            return False

    def youtube_closed(self, event_id):
        with self.lock:
            if self.youtube_event and self.youtube_event["id"] == self._safe_int(event_id):
                self.youtube_event["closed"] = True
                return True
            return False

    @staticmethod
    def _safe_int(value):
        try:
            return max(-10000, min(10000, int(value)))
        except (TypeError, ValueError):
            return 0

    def act(self, action):
        if action not in EFFECTS:
            raise ValueError(f"Unknown action: {action}")
        with self.lock:
            self.pet().interact(action)
            self.reaction = (REACTIONS.get(action, "happy"), self.clock() + REACTION_SECONDS)
        return self.state()

    def update_settings(self, changes):
        allowed = dict(behaviour={"wander", "sit", "follow", "adhd"}, desktop={"auto", "always", "off"}, size={"small", "large"})
        with self.lock:
            for key, value in changes.items():
                if key == "cat" and value in self.cats():
                    self.settings["cat"] = value
                elif key in allowed and value in allowed[key]:
                    self.settings[key] = value
                elif key == "peek" and isinstance(value, bool):
                    self.settings["peek"] = value
                elif key == "peek_minutes" and value in PEEK_MINUTES:
                    self.settings["peek_minutes"] = value
            self.save_settings()
        return self.state()

    # ---------- page presence / desktop ----------
    def presence(self, visible):
        with self.lock:
            self.page_visible = bool(visible)
            self.last_seen = self.clock()
            if visible:
                self.snoozed = False  # next minimize brings Mochi out again

    def snooze_desktop(self):
        with self.lock:
            self.snoozed = True

    def desktop_visible(self):
        mode = self.settings["desktop"]
        if self.snoozed:
            return False
        if mode == "always":
            return True
        if mode == "off":
            return False
        now = self.clock()
        if now - self.started < 4:  # give the page a moment to open
            return False
        page_on_screen = self.page_visible and now - self.last_seen < PAGE_TIMEOUT
        return not page_on_screen

    # ---------- background ----------
    def background_path(self):
        return self.data_dir / "background"

    def set_background(self, data, content_type):
        if not content_type.startswith("image/"):
            raise ValueError("Please upload an image file.")
        if len(data) > 15 * 1024 * 1024:
            raise ValueError("Image is too big (max 15 MB).")
        with self.lock:
            self.data_dir.mkdir(exist_ok=True)
            self.background_path().write_bytes(data)
            self.settings["background_type"] = content_type
            self.settings["background_version"] += 1
            self.save_settings()

    def clear_background(self):
        with self.lock:
            self.background_path().unlink(missing_ok=True)
            self.settings["background_type"] = None
            self.settings["background_version"] += 1
            self.save_settings()

    # ---------- chat ----------
    def reset_chat(self):
        with self.chat_lock:
            self.chat = None

    def send_chat(self, message):
        message = message.strip()[:2000]
        if not message:
            raise ValueError("Type a message first.")
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            self.act("chat")
            return random.choice(OFFLINE_REPLIES)

        from google.genai import errors, types
        from gemini_chat import SYSTEM_INSTRUCTIONS

        with self.chat_lock:
            self.gemini_client(api_key)
            model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

            def new_chat(history=None):
                return self.client.chats.create(
                    model=model,
                    config=types.GenerateContentConfig(system_instruction=SYSTEM_INSTRUCTIONS),
                    history=history,
                )

            if self.chat is None:
                self.chat = new_chat()
            history = list(self.chat.get_history())
            seen = ""
            if self.last_peek and self.clock() - self.last_peek["at"] < 600:
                seen = f"\n(A few minutes ago you peeked at the user's screen and thought: {self.last_peek['text']})"
            prompt = f"{self.pet().context()}{seen}\n\nUser message: {message}"
            try:
                reply = (self.chat.send_message(prompt).text or "").strip()
            except (errors.APIError, OSError) as exc:
                self.chat = new_chat(history)
                return f"(Request failed: {exc})"
            if not reply:
                self.chat = new_chat(history)
                return "*blinks* (No reply came back. Try rephrasing?)"
        self.act("chat")
        return reply

    # ---------- peek ----------
    def gemini_client(self, api_key):
        if self.client is None:
            from google import genai

            self.client = genai.Client(api_key=api_key)
        return self.client

    def can_peek(self):
        return bool(self.settings["peek"] and os.getenv("GEMINI_API_KEY"))

    def peek_comment(self, jpeg):
        """Ask Gemini for a tiny comment on a screenshot. Runs off the UI thread."""
        from google.genai import types
        from gemini_chat import SYSTEM_INSTRUCTIONS
        from pet_app.peek import PEEK_PROMPT, tidy

        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            return None
        client = self.gemini_client(api_key)
        response = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash"),
            contents=[
                types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"),
                f"{self.pet().context()}\n\n{PEEK_PROMPT}",
            ],
            config=types.GenerateContentConfig(system_instruction=SYSTEM_INSTRUCTIONS),
        )
        text = tidy(response.text)
        if text:
            with self.lock:
                self.last_peek = {"text": text, "at": self.clock()}
        return text
