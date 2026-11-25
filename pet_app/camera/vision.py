"""What the camera sees: you (a body mask), your hands and gestures, and objects.

Everything runs locally with MediaPipe. Frames are never saved or sent anywhere.
"""

import shutil
import ssl
import threading
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

MODEL_BASE = "https://storage.googleapis.com/mediapipe-models"
MODELS = {
    "segmenter": ("selfie_segmenter.tflite", f"{MODEL_BASE}/image_segmenter/selfie_segmenter/float16/latest/selfie_segmenter.tflite"),
    "gestures": ("gesture_recognizer.task", f"{MODEL_BASE}/gesture_recognizer/gesture_recognizer/float16/latest/gesture_recognizer.task"),
    "objects": ("efficientdet_lite0.tflite", f"{MODEL_BASE}/object_detector/efficientdet_lite0/int8/latest/efficientdet_lite0.tflite"),
    "face": ("face_landmarker.task", f"{MODEL_BASE}/face_landmarker/face_landmarker/float16/latest/face_landmarker.task"),
}

# MediaPipe hand landmark indexes
WRIST, THUMB_TIP, INDEX_MCP, INDEX_TIP, MIDDLE_MCP, RING_MCP, PINKY_MCP = 0, 4, 5, 8, 9, 13, 17
FINGERS = {"index": (8, 6), "middle": (12, 10), "ring": (16, 14), "pinky": (20, 18)}  # (tip, middle joint)


@dataclass
class Hand:
    points: list  # 21 (x, y) pixel positions
    gesture: str = "None"  # Open_Palm, Closed_Fist, Pointing_Up, Thumb_Up, Thumb_Down, Victory, ILoveYou, None

    @property
    def palm(self):
        idx = [WRIST, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP]
        return (float(np.mean([self.points[i][0] for i in idx])), float(np.mean([self.points[i][1] for i in idx])))

    @property
    def size(self):
        (x0, y0), (x1, y1) = self.points[WRIST], self.points[MIDDLE_MCP]
        return max(1.0, float(np.hypot(x1 - x0, y1 - y0)))

    @property
    def pinch_point(self):
        (x0, y0), (x1, y1) = self.points[THUMB_TIP], self.points[INDEX_TIP]
        return ((x0 + x1) / 2, (y0 + y1) / 2)

    @property
    def pinch_ratio(self):
        """Thumb-to-index gap compared to hand size: ~0.1 pinched, ~1 open."""
        (x0, y0), (x1, y1) = self.points[THUMB_TIP], self.points[INDEX_TIP]
        return float(np.hypot(x1 - x0, y1 - y0)) / self.size

    @property
    def pinching(self):
        return self.pinch_ratio < 0.35

    def extended(self, finger):
        """A finger is straight if its tip is clearly further from the wrist than its middle joint."""
        tip, joint = FINGERS[finger]
        wx, wy = self.points[WRIST]
        d = lambda i: float(np.hypot(self.points[i][0] - wx, self.points[i][1] - wy))
        return d(tip) > d(joint) * 1.15

    @property
    def pointing(self):
        """Only the index finger out (any direction)."""
        return (self.extended("index") and not self.pinching
                and not any(self.extended(f) for f in ("middle", "ring", "pinky")))


@dataclass
class Thing:
    label: str
    score: float
    box: tuple  # (x1, y1, x2, y2) pixels


@dataclass
class Perception:
    person_mask: np.ndarray | None = None  # float32 HxW, 1 = you
    hands: list = field(default_factory=list)
    things: list = field(default_factory=list)
    mouth: tuple | None = None  # (x, y, openness 0..1)
    face: dict | None = None  # expressions 0..1: pucker, smile, blink_l, blink_r
    face_fresh: bool = False  # True on frames where the face was actually checked


def ensure_models(folder, log=print):
    """Make sure the 4 small model files exist (about 17 MB in total)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    downloads = Path.home() / "Downloads"
    paths = {}
    for key, (name, url) in MODELS.items():
        target = folder / name
        if not target.is_file():
            if (downloads / name).is_file():
                shutil.copy(downloads / name, target)
            else:
                log(f"Downloading {name} (one time only)...")
                try:
                    import certifi

                    ctx = ssl.create_default_context(cafile=certifi.where())
                except ImportError:
                    ctx = ssl.create_default_context()
                with urllib.request.urlopen(url, context=ctx, timeout=60) as r, open(target, "wb") as f:
                    shutil.copyfileobj(r, f)
        paths[key] = str(target)
    return paths


class ObjectWatcher:
    """Object detection is slow (~100-200 ms), so it runs on its own thread
    and never makes the camera stutter."""

    def __init__(self, model_path):
        from mediapipe.tasks.python import BaseOptions, vision

        self.detector = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(
            base_options=BaseOptions(model_asset_path=model_path),
            running_mode=vision.RunningMode.IMAGE, score_threshold=0.45, max_results=8,
            category_denylist=["person"]))
        self.things = []
        self.pending = None
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.running = True
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def submit(self, image, scale):
        with self.lock:
            self.pending = (image, scale)
        self.wake.set()

    def loop(self):
        while self.running:
            self.wake.wait(0.5)
            self.wake.clear()
            with self.lock:
                job, self.pending = self.pending, None
            if job is None:
                continue
            image, (sx, sy) = job
            try:
                found = []
                for d in self.detector.detect(image).detections:
                    b, c = d.bounding_box, d.categories[0]
                    found.append(Thing(c.category_name, c.score, (b.origin_x * sx, b.origin_y * sy,
                                                                  (b.origin_x + b.width) * sx, (b.origin_y + b.height) * sy)))
                self.things = found
            except Exception:
                pass

    def close(self):
        self.running = False
        self.wake.set()
        self.thread.join(timeout=2)
        try:
            self.detector.close()
        except Exception:
            pass


class Perceiver:
    """Runs the MediaPipe models on camera frames. Hands get top priority."""

    PROCESS_WIDTH = 640  # models run on a smaller copy of the frame: faster, same accuracy

    def __init__(self, model_paths, max_hands=2):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self.mp = mp
        video = vision.RunningMode.VIDEO
        self.segmenter = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
            base_options=BaseOptions(model_asset_path=model_paths["segmenter"]),
            running_mode=video, output_confidence_masks=True, output_category_mask=False))
        self.gestures = vision.GestureRecognizer.create_from_options(vision.GestureRecognizerOptions(
            base_options=BaseOptions(model_asset_path=model_paths["gestures"]),
            running_mode=video, num_hands=max_hands,
            # Lower than default so a fast, blurry hand isn't dropped mid-throw.
            min_hand_detection_confidence=0.45, min_hand_presence_confidence=0.3, min_tracking_confidence=0.3))
        self.objects = ObjectWatcher(model_paths["objects"])
        self.face = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model_paths["face"]),
            running_mode=video, num_faces=1, output_face_blendshapes=True))
        self.last_ms = -1
        self.last_mask = None
        self.last_mouth = None
        self.last_face = None

    def process(self, frame_bgr, t_ms, detect_objects, want_face=True):
        h, w = frame_bgr.shape[:2]
        t_ms = max(int(t_ms), self.last_ms + 1)  # MediaPipe needs increasing timestamps
        self.last_ms = t_ms
        scale = min(1.0, self.PROCESS_WIDTH / w)
        small = cv2.resize(frame_bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA) if scale < 1 else frame_bgr
        rgb = np.ascontiguousarray(small[:, :, ::-1])
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)

        # Hands first: they matter most for throwing. Landmarks are 0..1, so
        # they map straight back to the full-size frame.
        hands = []
        res = self.gestures.recognize_for_video(image, t_ms)
        for i, landmarks in enumerate(res.hand_landmarks):
            gesture = res.gestures[i][0].category_name if i < len(res.gestures) and res.gestures[i] else "None"
            hands.append(Hand(points=[(lm.x * w, lm.y * h) for lm in landmarks], gesture=gesture or "None"))

        seg = self.segmenter.segment_for_video(image, t_ms)
        if seg.confidence_masks:
            m = seg.confidence_masks[0].numpy_view()
            m = m.reshape(m.shape[0], m.shape[1]).astype(np.float32)
            self.last_mask = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)

        if want_face:
            self.last_mouth = self.last_face = None
            face = self.face.detect_for_video(image, t_ms)
            if face.face_landmarks:
                lm = face.face_landmarks[0]
                scores = {c.category_name: c.score for c in face.face_blendshapes[0]} if face.face_blendshapes else {}
                # 13 / 14 = middle of the upper and lower lip
                self.last_mouth = ((lm[13].x + lm[14].x) / 2 * w, (lm[13].y + lm[14].y) / 2 * h, float(scores.get("jawOpen", 0.0)))
                self.last_face = dict(
                    pucker=float(scores.get("mouthPucker", 0.0)),
                    smile=float((scores.get("mouthSmileLeft", 0.0) + scores.get("mouthSmileRight", 0.0)) / 2),
                    blink_l=float(scores.get("eyeBlinkLeft", 0.0)),
                    blink_r=float(scores.get("eyeBlinkRight", 0.0)),
                )

        if detect_objects:
            self.objects.submit(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb.copy()), (1 / scale, 1 / scale))
        return Perception(person_mask=self.last_mask, hands=hands, things=self.objects.things,
                          mouth=self.last_mouth, face=self.last_face, face_fresh=want_face)

    def close(self):
        for task in (self.segmenter, self.gestures, self.objects, self.face):
            try:
                task.close()
            except Exception:
                pass
