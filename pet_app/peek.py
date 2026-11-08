"""Mochi's 'peek': grab a small screenshot so Gemini can comment on it.

Screenshots are kept in memory only, never saved to disk.
"""

import io

PEEK_PROMPT = (
    "[Screen peek] This is a small screenshot of the user's screen right now. "
    "The little cat sitting on the desktop is you. React to what the user is doing "
    "with ONE tiny in-character comment, at most 8 words, like a thought bubble. "
    "Do not repeat or read out personal details such as names, messages, emails, "
    "passwords, numbers or private content; describe the activity in general "
    "terms instead (e.g. 'ooh, coding again?'). No quotes, no emojis."
)


def capture_screen(max_width=1024):
    """Return the primary screen as JPEG bytes, shrunk to save tokens."""
    from PIL import ImageGrab  # Pillow

    image = ImageGrab.grab().convert("RGB")
    if image.width > max_width:
        image = image.resize((max_width, round(image.height * max_width / image.width)))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=70)
    return buffer.getvalue()


def tidy(text, limit=80):
    text = " ".join((text or "").replace('"', "").split())
    if len(text) > limit:
        text = text[: limit - 3].rsplit(" ", 1)[0] + "..."
    return text
