"""Mochi desktop pet: opens the Mochi page and puts Mochi on your desktop.

Run with: uv run python desktop_pet.py
Options:  --no-desktop   only run the web page (no desktop cat)
          --no-browser   don't open the page automatically
          --port 8765    choose the port
"""

import argparse
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

from dotenv import load_dotenv

from pet_app.hub import PetHub
from pet_app.server import start_server

BASE_DIR = Path(__file__).resolve().parent


def open_app_window(url):
    """Open the page in its own app-style window (Edge/Chrome), else a normal tab."""
    candidates = []
    if sys.platform == "win32":
        for base in filter(None, [os.getenv("PROGRAMFILES(X86)"), os.getenv("PROGRAMFILES"), os.getenv("LOCALAPPDATA")]):
            candidates += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                           Path(base) / "Google/Chrome/Application/chrome.exe"]
    elif sys.platform == "darwin":
        for base in [Path("/Applications"), Path.home() / "Applications"]:
            candidates += [base / "Google Chrome.app/Contents/MacOS/Google Chrome",
                           base / "Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    else:
        candidates += [Path(p) for p in map(shutil.which, ["google-chrome", "chromium", "microsoft-edge"]) if p]
    for exe in candidates:
        if exe.is_file():
            try:
                subprocess.Popen([str(exe), f"--app={url}", "--window-size=1180,820"])
                return
            except OSError:
                pass
    webbrowser.open(url)


def main():
    parser = argparse.ArgumentParser(description="Mochi desktop pet")
    parser.add_argument("--no-desktop", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    if not args.no_desktop:
        try:
            if sys.platform == "darwin":
                from pet_app.desktop_mac import DesktopCat
            else:
                from pet_app.desktop import DesktopCat
        except ModuleNotFoundError as exc:
            if exc.name not in {"tkinter", "_tkinter"}:
                raise
            hint = "Install Python with Tkinter support."
            parser.exit(1, f"Desktop Mochi needs Tkinter. {hint}\n"
                           "You can also run with --no-desktop for the web page only.\n")

    load_dotenv(BASE_DIR / ".env")
    hub = PetHub(BASE_DIR)
    server, url = start_server(hub, args.port)
    print(f"Mochi is running at {url}")
    print("Close this terminal or press Ctrl+C to stop.")
    if not args.no_browser:
        open_app_window(url)

    try:
        if args.no_desktop:
            import time

            while True:
                time.sleep(1)
        else:
            DesktopCat(hub, lambda: open_app_window(url)).run()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        print("Bye from Mochi!")


if __name__ == "__main__":
    main()
