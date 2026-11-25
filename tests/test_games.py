import json
import threading
import unittest
import urllib.request

from pet_app.games import GAMES, game_page
from pet_app.games import cat_planner
from pet_app.games.mochi_player import GameBrain

MAP = [
    "################################",
    "#..............................#",
    "#...........................D..#",
    "#...........................D..#",
    "#...........................D..#",
    "#.........................F.D.T#",
    "#........................#######",
    "#..............................#",
    "#.....................###......#",
    "#..............................#",
    "#..................###.........#",
    "#..............................#",
    "#...............###............#",
    "#.ec.p.........................#",
    "########WW##LL##################",
    "################################",
]


def obs(gate=True):
    body = lambda c: {"x": c * 32 + 4, "y": 14 * 32 - 28, "w": 24, "h": 28, "vx": 0, "vy": 0, "onGround": True}
    return {"tick": 0, "tile": 32, "grid": MAP, "cat": body(3), "player": body(2),
            "catDoor": {"c": 30, "r": 5}, "playerDoor": {"c": 26, "r": 5}, "plate": {"c": 5, "r": 13}, "gateOpen": gate}


class FakeHub:
    def __init__(self):
        self.actions = []

    def act(self, action):
        self.actions.append(action)


class GamesTests(unittest.TestCase):
    def test_registry_points_at_real_pages(self):
        for g in GAMES:
            if g.get("file"):
                self.assertTrue(game_page(g["id"]).is_file())
            else:
                self.assertTrue(g["url"].startswith("/"))
        self.assertIsNone(game_page("nope"))

    def test_planner_reaches_the_door(self):
        o = obs()
        frames = [tuple(f) for f in cat_planner.decide(o, "door")["queue"]]
        w = cat_planner.World(o)
        s = (o["cat"]["x"], o["cat"]["y"], 0, True)
        for l, r, j in frames:
            s = cat_planner.step(w, s, r - l, j)
        self.assertEqual(cat_planner.cell(s[0], s[1] + 27), (30, 5))

    def test_track_matches_the_route(self):
        # the game compares Mochi with this every frame to catch drift (like starting a frame early)
        o = obs()
        out = cat_planner.decide(o, "door")
        self.assertEqual(len(out["track"]), len(out["queue"]))
        self.assertEqual(out["track"][0], [o["cat"]["x"], o["cat"]["y"]])

    def test_plate_goal_walks_to_the_plate(self):
        o = obs(False)
        o["cat"]["x"] = 10 * 32 + 4  # start to the right of the plate
        frames = cat_planner.decide(o, "plate")["queue"]
        w, s = cat_planner.World(o), (o["cat"]["x"], o["cat"]["y"], 0, True)
        for l, r, j in frames:
            s = cat_planner.step(w, s, r - l, j)
        self.assertEqual(cat_planner.cell(s[0], s[1] + 27), (5, 13))
        o["cat"]["x"] = 5 * 32 + 4  # already on it: stay put
        self.assertTrue(all(f == [0, 0, 0] for f in cat_planner.decide(o, "plate")["queue"]))

    def test_teamwork_overrides_gemini_goal_in_coop(self):
        import os
        from pet_app.games import mochi_player
        os.environ["GEMINI_API_KEY"] = "fake"
        brain = GameBrain(FakeHub())
        brain.ask_gemini = lambda *a: dict(goal="follow", say="hi", emotion="happy", ai=True)
        self.assertEqual(brain.think("you_at_gate", obs(False), "coop")["goal"], "plate")
        brain.calls = []
        self.assertEqual(brain.think("gate_open", obs(), "coop")["goal"], "door")
        brain.calls = []
        self.assertEqual(brain.think("tick", obs(), "coop")["goal"], "follow")  # otherwise Gemini decides
        os.environ.pop("GEMINI_API_KEY")

    def test_cat_waits_in_front_of_the_gate_not_in_embers_door(self):
        o = obs(False)
        frames = cat_planner.decide(o, "door")["queue"]
        w, s = cat_planner.World(o), (o["cat"]["x"], o["cat"]["y"], 0, True)
        for l, r, j in frames:
            s = cat_planner.step(w, s, r - l, j)
        self.assertEqual(cat_planner.cell(s[0], s[1] + 27), (27, 5))  # gate is column 28, orange door 26

    def test_mochi_as_ember_reaches_orange_door_without_touching_water(self):
        o = obs(False)
        o.update(catDoor={"c": 26, "r": 5}, hazards=["W", "G"], me="fire")
        frames = cat_planner.decide(o, "door")["queue"]
        w, s = cat_planner.World(o), (o["cat"]["x"], o["cat"]["y"], 0, True)
        for l, r, j in frames:
            s = cat_planner.step(w, s, r - l, j)
            self.assertFalse(cat_planner.deadly(w, s))
        self.assertEqual(cat_planner.cell(s[0], s[1] + 27), (26, 5))

    def test_teamwork_depends_on_who_mochi_plays(self):
        import os
        os.environ.pop("GEMINI_API_KEY", None)
        brain = GameBrain(FakeHub())
        self.assertEqual(brain.think("start", obs(False), "coop", me="fire")["goal"], "plate")  # Ember holds the gate
        self.assertEqual(brain.think("you_home", obs(False), "coop", me="fire")["goal"], "door")
        self.assertEqual(brain.think("start", obs(False), "coop", me="water")["goal"], "door")
        self.assertEqual(brain.think("start", obs(), "race", me="fire")["goal"], "door")

    def test_wait_stands_still(self):
        self.assertTrue(all(f == [0, 0, 0] for f in cat_planner.decide(obs(), "wait")["queue"]))

    def test_brain_without_key_uses_rules(self):
        import os
        os.environ.pop("GEMINI_API_KEY", None)
        hub = FakeHub()
        out = GameBrain(hub).think("gate_closed", obs(False), "coop")
        self.assertEqual(out["goal"], "door")
        self.assertFalse(out["ai"])
        self.assertIsNone(GameBrain(hub).think("tick", obs(), "coop")["goal"])
        GameBrain(hub).think("win", obs(), "coop")
        self.assertEqual(hub.actions, ["play"])


class GameRouteTests(unittest.TestCase):
    def test_routes(self):
        import tempfile
        from pathlib import Path
        from http.server import ThreadingHTTPServer
        from pet_app.hub import PetHub
        from pet_app.server import make_handler

        tmp = tempfile.mkdtemp()
        hub = PetHub(Path(tmp))
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(hub))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_port}"
        try:
            self.assertIn(b"Mochi's games", urllib.request.urlopen(base + "/games").read())
            self.assertEqual(json.load(urllib.request.urlopen(base + "/api/games"))[0]["id"], "ember-and-cat")
            self.assertIn(b"drawMochi", urllib.request.urlopen(base + "/games/ember-and-cat").read())
            req = urllib.request.Request(base + "/api/games/ember-and-cat/act", json.dumps({"obs": obs(), "goal": "door"}).encode(),
                                         {"Content-Type": "application/json"})
            self.assertGreater(len(json.load(urllib.request.urlopen(req))["queue"]), 50)
            self.assertIn(b"MOCHI DANCE BATTLE", urllib.request.urlopen(base + "/rhythm/").read())
            self.assertIn(b"MochiFeel", urllib.request.urlopen(base + "/mochi-feel.js").read())
            for js in ("game.js", "engine.js", "audio.js", "song.js", "style.css"):
                self.assertEqual(urllib.request.urlopen(base + "/rhythm/" + js).status, 200)
            with self.assertRaises(urllib.error.HTTPError):  # only listed music files are served
                urllib.request.urlopen(base + "/rhythm/music/../server.py")
            bad = urllib.request.Request(base + "/api/games/ember-and-cat/act", b'{"obs": {}}', {"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(bad)
            self.assertEqual(ctx.exception.code, 400)
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
