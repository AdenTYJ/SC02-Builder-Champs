"""Tiny local web server for the Mochi page (standard library only)."""

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from pet_app.hub import EMOTIONS, SPRITES

WEB = Path(__file__).resolve().parent / "web"
STATIC = {"/": "index.html", "/style.css": "style.css", "/app.js": "app.js", "/games": "games.html",
          "/mochi-feel.js": "mochi-feel.js", "/race/": "race/index.html",
          "/rhythm/": "rhythm/index.html", "/rhythm/style.css": "rhythm/style.css",
          "/rhythm/game.js": "rhythm/game.js", "/rhythm/audio.js": "rhythm/audio.js",
          "/rhythm/engine.js": "rhythm/engine.js", "/rhythm/song.js": "rhythm/song.js"}


def make_handler(hub):
    game_brain = []  # created on first use (Mochi's brain for games)

    def brain():
        if not game_brain:
            from pet_app.games.mochi_player import GameBrain

            game_brain.append(GameBrain(hub))
        return game_brain[0]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the terminal quiet
            pass

        # ---------- responses ----------
        def send_bytes(self, data, content_type, status=200):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def send_json(self, payload, status=200):
            self.send_bytes(json.dumps(payload).encode(), "application/json", status)

        def read_body(self, limit=16 * 1024 * 1024):
            length = int(self.headers.get("Content-Length") or 0)
            if length > limit:
                raise ValueError("Upload too big.")
            return self.rfile.read(length)

        def read_json(self):
            try:
                data = json.loads(self.read_body(64 * 1024) or b"{}")
            except ValueError:
                raise ValueError("Bad JSON")
            if not isinstance(data, dict):
                raise ValueError("Bad JSON")
            return data

        # ---------- routes ----------
        def do_GET(self):
            path = urlparse(self.path).path
            if path in STATIC:
                file = WEB / STATIC[path]
                kind = mimetypes.guess_type(file.name)[0] or "text/plain"
                return self.send_bytes(file.read_bytes(), kind + "; charset=utf-8")
            if path == "/api/state":
                return self.send_json(hub.state())
            if path.startswith("/rhythm/music/"):
                name = path.removeprefix("/rhythm/music/")
                if name and "/" not in name and Path(name).suffix.lower() in {".ogg", ".mp3", ".wav"}:
                    music = WEB / "rhythm" / "music" / name
                    if music.is_file():
                        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
                        return self.send_bytes(music.read_bytes(), kind)
            if path == "/api/games":
                from pet_app.games import GAMES

                return self.send_json(GAMES)
            if path.startswith("/games/"):
                from pet_app.games import game_page

                page = game_page(path.split("/")[2])
                if page and page.is_file():
                    return self.send_bytes(page.read_bytes(), "text/html; charset=utf-8")
            if path.startswith("/sprites/"):
                parts = path.split("/")[2:]  # cat/emotion.png
                if len(parts) == 2 and parts[0] in hub.cats() and parts[1].removesuffix(".png") in EMOTIONS:
                    return self.send_bytes((SPRITES / parts[0] / parts[1]).read_bytes(), "image/png")
            if path == "/background" and hub.settings["background_type"] and hub.background_path().is_file():
                return self.send_bytes(hub.background_path().read_bytes(), hub.settings["background_type"])
            self.send_json({"error": "Not found"}, 404)

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                if path == "/api/action":
                    return self.send_json(hub.act(self.read_json().get("action", "")))
                if path == "/api/settings":
                    return self.send_json(hub.update_settings(self.read_json()))
                if path == "/api/presence":
                    hub.presence(self.read_json().get("visible", False))
                    return self.send_json({"ok": True})
                if path == "/api/chat":
                    reply = hub.send_chat(str(self.read_json().get("message", "")))
                    return self.send_json({"reply": reply, "state": hub.state()})
                if path == "/api/camera":
                    if self.read_json().get("on", True):
                        hub.start_camera()
                    else:
                        hub.stop_camera()
                    return self.send_json(hub.state())
                if path.startswith("/api/games/"):
                    parts = path.split("/")  # /api/games/<id>/<act|think>
                    if len(parts) == 5 and parts[3] == "ember-and-cat":
                        data = self.read_json()
                        obs = data.get("obs")
                        if not isinstance(obs, dict) or "grid" not in obs or "cat" not in obs:
                            raise ValueError("Missing game state")
                        if parts[4] == "act":
                            from pet_app.games.cat_planner import decide

                            try:
                                plan = decide(obs, data.get("goal", "door"))
                            except (KeyError, IndexError, TypeError) as exc:
                                raise ValueError(f"Bad game state: {exc}")
                            return self.send_json(plan)
                        if parts[4] == "think":
                            return self.send_json(brain().think(str(data.get("event", "tick"))[:20], obs,
                                                                "race" if data.get("mode") == "race" else "coop",
                                                                int(data.get("deaths") or 0), data.get("me")))
                if path == "/api/chat/reset":
                    hub.reset_chat()
                    return self.send_json({"ok": True})
                if path == "/api/background":
                    kind = self.headers.get("Content-Type", "")
                    hub.set_background(self.read_body(), kind)
                    return self.send_json(hub.state())
            except ValueError as exc:
                return self.send_json({"error": str(exc)}, 400)
            self.send_json({"error": "Not found"}, 404)

        def do_DELETE(self):
            if urlparse(self.path).path == "/api/background":
                hub.clear_background()
                return self.send_json(hub.state())
            self.send_json({"error": "Not found"}, 404)

    return Handler


def start_server(hub, port=8765):
    """Start in a background thread; falls back to any free port if busy."""
    import threading

    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(hub))
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(hub))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"
