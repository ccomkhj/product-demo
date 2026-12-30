"""Finds the face and its parts in a photo, on this computer, for doodle_fit.py to measure.

Two detector models (20 MB, Apache-2.0) are downloaded once into $XDG_CACHE_HOME/product-demo/face and
checked against pinned digests.
"""

import hashlib
import os
import sys
import urllib.request
from pathlib import Path

import cv2
import mediapipe
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

STORE = "https://storage.googleapis.com/mediapipe-models/"
MODELS = {
    "face_landmarker.task": (
        "face_landmarker/face_landmarker/float16/1/face_landmarker.task",
        "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
    ),
    "selfie_multiclass.tflite": (
        "image_segmenter/selfie_multiclass_256x256/float32/1/selfie_multiclass_256x256.tflite",
        "c6748b1253a99067ef71f7e26ca71096cd449baefa8f101900ea23016507e0e0",
    ),
}


class FitError(RuntimeError):
    """Raised when a photo can't be measured."""


def fetch(name):
    """The detector model's path; downloads it the first time."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    target = base / "product-demo" / "face" / name
    if not target.exists():
        address, digest = MODELS[name]
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"face: downloading {name} (once) into {target.parent}", file=sys.stderr)
        with urllib.request.urlopen(STORE + address, timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise FitError(f"{name} failed its checksum; try again")
        partial = target.with_suffix(".part")
        partial.write_bytes(data)
        partial.rename(target)
    return str(target)


class Detector:
    """MediaPipe's face points and person mask, loaded once."""

    def __init__(self):
        self.points = vision.FaceLandmarker.create_from_options(
            vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=fetch("face_landmarker.task")),
                num_faces=2,
            )
        )

    def found(self, image):
        """What the detector says about the one face in an image."""
        found = self.points.detect(_picture(image))
        if len(found.face_landmarks) != 1:
            seen = "no face" if not found.face_landmarks else "more than one face"
            raise FitError(f"{seen} found; use a photo of one person, seen from the front")
        return found

    def mask(self, image):
        """How sure it is of each kind (hair, face skin and so on) in every pixel."""
        options = vision.ImageSegmenterOptions(
            base_options=BaseOptions(model_asset_path=fetch("selfie_multiclass.tflite")),
            output_confidence_masks=True,
        )
        with vision.ImageSegmenter.create_from_options(options) as segmenter:
            kinds = segmenter.segment(_picture(image)).confidence_masks
            return np.stack([np.squeeze(k.numpy_view()).copy() for k in kinds], -1)


def _picture(image):
    return mediapipe.Image(
        image_format=mediapipe.ImageFormat.SRGB, data=np.ascontiguousarray(image)
    )


def read_photo(path):
    """The photo as RGB, upright as the camera says; see-through parts become grey."""
    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if image is None:
        raise FitError(f"can't read {path}; use a JPEG or PNG")
    if image.ndim == 3 and image.shape[2] == 4:
        clear = image[..., 3:] / 255
        image = (image[..., :3] * clear + 150 * (1 - clear)).astype(np.uint8)
    else:
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)  # this one turns it by its EXIF
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
