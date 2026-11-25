"""Mochi on your webcam: walks around you, hides behind you, sits on things,
and reacts to your hands. Everything runs on your computer; camera frames are
never saved or sent anywhere.

Run:  uv run python camera_pet.py
      uv run python camera_pet.py --camera 1      (another webcam)
      uv run python camera_pet.py --source clip.mp4   (a video or photo instead)
"""

import argparse
import sys
import threading
import time
from pathlib import Path

import cv2

from pet_app.camera.brain import CameraMochi
from pet_app.camera.render import Renderer
from pet_app.camera.vision import Perceiver, ensure_models
from pet_app.hub import PetHub

BASE_DIR = Path(__file__).resolve().parent
WINDOW = "Mochi Camera (Q to quit)"
KEY_ACTIONS = {ord("f"): "feed", ord("p"): "play", ord("s"): "sleep", ord("c"): "celebrate"}


class Grabber:
    """Reads the webcam on its own thread, so we always use the newest frame
    and never wait on the camera (smoother, fewer missed fast movements)."""

    def __init__(self, cap):
        self.cap = cap
        self.frame = None
        self.count = 0
        self.ok = True
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def loop(self):
        while self.ok:
            ok, frame = self.cap.read()
            if not ok:
                self.ok = False
                break
            with self.lock:
                self.frame = frame
                self.count += 1

    def read(self, last_count):
        """Wait (briefly) for a frame newer than last_count."""
        for _ in range(200):
            with self.lock:
                if self.frame is not None and self.count != last_count:
                    return self.frame, self.count
            if not self.ok:
                return None, last_count
            time.sleep(0.002)
        return self.frame, self.count


def open_source(args):
    if args.source:
        path = Path(args.source)
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp"}:
            image = cv2.imread(str(path))
            if image is None:
                sys.exit(f"Can't read {path}")
            return None, image
        return cv2.VideoCapture(str(path)), None
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    cap = cv2.VideoCapture(args.camera, backend)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))  # lets most webcams go faster
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    cap.set(cv2.CAP_PROP_FPS, 60)  # 60 if the webcam can, otherwise it stays at 30
    if not cap.isOpened():
        sys.exit("Couldn't open the webcam. Close other apps using it (Zoom, Teams, Discord) or try --camera 1.")
    return cap, None


def main():
    parser = argparse.ArgumentParser(description="Mochi on your webcam")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--source", help="video or image file instead of the webcam")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--no-mirror", action="store_true")
    args = parser.parse_args()

    print("Loading Mochi's eyes (vision models)...")
    try:
        models = ensure_models(BASE_DIR / ".pet_app_data" / "models")
    except OSError as exc:
        sys.exit(f"Couldn't download the vision models: {exc}")
    perceiver = Perceiver(models)
    hub = PetHub(BASE_DIR)
    hub_state = hub.state()
    cap, still = open_source(args)
    grabber = Grabber(cap) if cap is not None and not args.source else None
    frame_no = 0
    renderer = Renderer()
    mochi = None
    show_help, debug = True, False
    last_detect = 0.0
    last_hub = time.monotonic()
    prev = time.monotonic()
    start = prev
    fps = 0.0
    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
    print("Mochi is on camera! Press Q in the window to quit.")

    try:
        while True:
            if still is not None:
                frame = still.copy()
            elif grabber is not None:
                frame, frame_no = grabber.read(frame_no)
                if frame is None:
                    print("The webcam stopped sending pictures.")
                    break
            else:
                ok, frame = cap.read()
                if not ok:
                    if args.source:  # loop a video file
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    print("The webcam stopped sending pictures.")
                    break
            if not args.no_mirror and not args.source:
                frame = cv2.flip(frame, 1)  # like a mirror, so moving right moves right
            h, w = frame.shape[:2]
            if mochi is None:
                mochi = CameraMochi(w, h)
                scale = min(1.0, 1280 / w)
                cv2.resizeWindow(WINDOW, int(w * scale), int(h * scale))

            now = time.monotonic()
            dt = min(0.1, now - prev)
            prev = now
            fps = 0.9 * fps + 0.1 * (1 / dt) if dt > 0 else fps

            detect = now - last_detect > 0.4  # objects change slowly, save CPU
            if detect:
                last_detect = now
            # The mouth only matters when Mochi is up near your face; otherwise
            # check it now and then, to keep the frame rate (and hands) fast.
            want_face = mochi.mode in ("held", "flying", "eaten") or frame_no % 2 == 0
            seen = perceiver.process(frame, (now - start) * 1000, detect, want_face)
            if now - last_hub > 1.0:
                hub_state = hub.state()
                last_hub = now
            if still is not None:
                frame_no += 1
            for action in mochi.update(seen, hub_state, dt):
                hub_state = hub.act(action)

            cv2.imshow(WINDOW, renderer.draw(frame, mochi, seen, hub_state, show_help, debug, fps))
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            if key in KEY_ACTIONS:
                hub_state = hub.act(KEY_ACTIONS[key])
                if key == ord("c"):
                    mochi.burst("confetti", 24)
                    mochi.jump()
                elif key == ord("f"):
                    mochi.burst("crumb", 10)
                    mochi.say("nom nom!", 2, force=True)
            elif key == ord("h"):
                show_help = not show_help
            elif key == ord("d"):
                debug = not debug
            elif key == ord("n"):
                cats = hub_state.get("cats") or ["brown"]
                cat = hub_state["settings"]["cat"]
                hub_state = hub.update_settings({"cat": cats[(cats.index(cat) + 1) % len(cats)] if cat in cats else cats[0]})
            if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break  # window closed with the X button
    finally:
        if grabber is not None:
            grabber.ok = False
            grabber.thread.join(timeout=1)
        if cap is not None:
            cap.release()
        perceiver.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
