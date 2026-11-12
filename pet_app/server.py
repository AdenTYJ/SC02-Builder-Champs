"""Tiny local web server for the Mochi page (standard library only)."""

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from pet_app.hub import EMOTIONS, SPRITES

WEB = Path(__file__).resolve().parent / "web"
STATIC = {"/": "index.html", "/style.css": "style.css", "/app.js": "app.js"}


def make_handler(hub):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the terminal quiet
            pass

        # ---------- responses ----------
        def send_bytes(self, data, content_type, status=200):
            self.send_response(status)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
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
            if path.startswith("/sprites/"):
                parts = path.split("/")[2:]  # cat/emotion.png
                if len(parts) == 2 and parts[0] in hub.cats() and parts[1].removesuffix(".png") in EMOTIONS:
                    return self.send_bytes((SPRITES / parts[0] / parts[1]).read_bytes(), "image/png")
            if path == "/background" and hub.settings["background_type"] and hub.background_path().is_file():
                return self.send_bytes(hub.background_path().read_bytes(), hub.settings["background_type"])
            self.send_json({"error": "Not found"}, 404)

        def do_OPTIONS(self):
            self.send_bytes(b"", "text/plain", 204)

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
                if path == "/api/youtube-detected":
                    return self.send_json(hub.report_youtube_visit(self.read_json()))
                if path == "/api/youtube-close-ready":
                    return self.send_json({"ok": hub.youtube_close_ready(self.read_json().get("id"))})
                if path == "/api/youtube-closed":
                    return self.send_json({"ok": hub.youtube_closed(self.read_json().get("id"))})
                if path == "/api/chat":
                    reply = hub.send_chat(str(self.read_json().get("message", "")))
                    return self.send_json({"reply": reply, "state": hub.state()})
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
