"""Mini games you play with (or against) Mochi.

To add a game: put its HTML page in this folder and add an entry to GAMES.
"""

from pathlib import Path

HERE = Path(__file__).resolve().parent

GAMES = [
    dict(
        id="ember-and-cat",
        file="ember_and_cat.html",
        title="Ember & Cat",
        blurb="A platformer for two. You're Ember (fire), Mochi is the Cat (water). "
              "Co-op: hold the gold plate so Mochi can get through the gate. Race: first to the door wins.",
        players="You + Mochi",
        controls="Arrow keys or WASD",
    ),
    dict(
        id="dance",
        url="/rhythm/",  # lives in pet_app/web/rhythm/ (also opens from the Dance button)
        title="Dance with Mochi",
        blurb="A four-arrow rhythm battle. Hit the arrows on the beat and try to outscore Mochi's dance moves.",
        players="You vs Mochi",
        controls="Arrow keys, Space to pause",
    ),
    dict(
        id="dash",
        url="/race/",  # lives in pet_app/web/race/ (also opens from the Mochi Dash button)
        title="Mochi Dash",
        blurb="A side-scrolling race against Mochi. Jump crates, slide under gates and grab food and energy. "
              "Hard Survival adds mood goals you both need to reach before crossing the finish.",
        players="You vs Mochi",
        controls="Space/Up jump, Down slide, P pause",
    ),
]


def get_game(game_id):
    return next((g for g in GAMES if g["id"] == game_id), None)


def game_page(game_id):
    game = get_game(game_id)
    return (HERE / game["file"]) if game and game.get("file") else None
