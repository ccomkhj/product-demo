# /// script
# requires-python = ">=3.11"
# dependencies = ["mediapipe==1.5.0", "numpy==2.5.5", "scipy==1.18.1"]
# ///
"""Turn photos of a person's face into the measured head assets/head-anime.js and head.js draw.

Usage:
    uv run --script scripts/face_fit.py PHOTO [MORE...] --out LOOK.json [--rounds N]

character.py fit runs this; it is a separate script so that character.py stays stdlib only and uv
installs MediaPipe into its own cached environment. Two detector models (20 MB, Apache-2.0) are
downloaded once into $XDG_CACHE_HOME/product-demo/face and checked against pinned digests. The
photo is read here, on this computer, and goes nowhere: head.json, beside the look, holds shapes
and tones. A look that is there already keeps what a front photo doesn't settle.

How it works: the face model knows how faces differ. The head is drawn, the same detector looks at
the drawing and at the photo, and the model is bent until both give the same points. Then the
photo's light is divided out of the skin, and the hair's outline is read. Of more photos only the
traits are used, their middle value: a smile or a lens bends one photo, seldom all. Needs Node and Chrome.
"""

import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import mediapipe
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
from scipy.optimize import least_squares, minimize
from scipy.spatial.transform import Rotation

from character import HEAD_FILE, HEAD_VERSION, complete, merged

SCRIPTS = Path(__file__).resolve().parent
ASSETS = SCRIPTS.parent / "assets"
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
SIZE = 600  # the photo is cut to the head and brought to this many pixels a side
DISTANCE = (
    90.0  # centimetres from the camera to the head: a portrait taken at arm's length and more
)
HAIR, FACE_SKIN = 1, 3  # what the segmenter calls them
MIN_FACE_PX = 120
MOST_TURNED = 20  # degrees; beyond it the far eye and mouth corner are hidden, and are drawn wrong

# MediaPipe's points for the 68 the face model marks, to start from.
START = [
    127, 234, 93, 132, 58, 136, 150, 176, 152, 400, 379, 365, 288, 361, 323, 454, 356, 70, 63, 105,
    66, 107, 336, 296, 334, 293, 300, 168, 197, 5, 4, 75, 97, 2, 326, 305, 33, 160, 158, 133, 153,
    144, 362, 385, 387, 263, 373, 380, 61, 39, 37, 0, 267, 269, 291, 405, 314, 17, 84, 181, 78, 82,
    13, 312, 308, 317, 14, 87,
]  # fmt: skip
LIPS = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
RIGHT_EYE = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
LEFT_EYE = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
RIGHT_BROW = [46, 53, 52, 65, 55, 107, 66, 105, 63, 70]
LEFT_BROW = [276, 283, 282, 295, 285, 336, 296, 334, 293, 300]
OVAL = [
    127, 234, 93, 132, 58, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397, 288,
    361, 323, 454, 356,
]  # fmt: skip
IRISES = (473, 468)  # the person's left one, then the right: the order of the model's eyes
# What the detector calls each expression of the model.
SCORES = {
    "jawOpen": "jawOpen",
    "smile": "mouthSmile",
    "upper": "mouthUpperUp",
    "lower": "mouthLowerDown",
    "blink": "eyeBlink",
    "squint": "eyeSquint",
    "cheeks": "cheekSquint",
    "browUp": "browOuterUp",
    "browDown": "browDown",
}


# The outline's directions, and the features a caricature pushes.
AROUND, UPWARD = 48, 32
TRAITS = (
    "face", "jaw", "ears", "eyeWidth", "eyeHeight", "eyeGap", "eyeTilt", "browHeight", "browTilt",
    "noseWidth", "noseOut", "mouthWidth", "lips",
)  # fmt: skip


class FitError(RuntimeError):
    """Raised when a photo can't become a head."""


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
                output_face_blendshapes=True,
                num_faces=2,
            )
        )

    def look(self, image):
        """Points in pixels and expression scores of the one face in an image."""
        found = self.points.detect(_picture(image))
        if len(found.face_landmarks) != 1:
            seen = "no face" if not found.face_landmarks else "more than one face"
            raise FitError(f"{seen} found; use a photo of one person, seen from the front")
        height, width = image.shape[:2]
        points = np.array([[p.x * width, p.y * height] for p in found.face_landmarks[0]])
        return points, {c.category_name: c.score for c in found.face_blendshapes[0]}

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


def cut(image, detector):
    """The head with room for its hair, always at the same scale, so every photo is fitted alike."""
    points, _ = detector.look(image)
    eyes, chin = (points[33] + points[263]) / 2, points[152]
    face = np.linalg.norm(chin - eyes)
    if face < MIN_FACE_PX / 2:
        raise FitError(f"the face is {2 * face:.0f} px tall; use a photo with a larger one")
    side = 2.85 * face
    x, y = eyes + [0, 0.18 * face] - side / 2
    scale = SIZE / side
    move = np.array([[scale, 0, -x * scale], [0, scale, -y * scale]])
    how = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
    return cv2.warpAffine(image, move, (SIZE, SIZE), flags=how, borderValue=(150, 150, 150))


class Model:
    """The face model and the numbers that make it one person: turn, place, zoom, shape, expression."""

    def __init__(self):
        data = np.load(ASSETS / "face-model.npz")
        mesh = json.loads((ASSETS / "head-mesh.json").read_text())

        def unpack(text):
            return np.frombuffer(base64.b64decode(text), "u2")

        self.mean = data["mean"].astype(float)
        self.shapes = data["shapes"] * data["factors"][:, None, None]
        self.eyes, self.eye_shapes = data["eyes"].astype(float), data["eye_shapes"].astype(float)
        self.names = [str(name) for name in data["expression_names"]]
        self.expressions = data["expressions"].astype(float)
        self.landmarks = data["landmarks"]
        self.count = mesh["count"]
        home = np.r_[np.arange(self.count), unpack(mesh["twin"])]
        self.triangles = {k: home[unpack(v)].reshape(-1, 3) for k, v in mesh["index"].items()}
        self.uv = unpack(mesh["uv"]).reshape(-1, 2)[: self.count] / 65535 * 8
        self.kinds = len(self.shapes)
        self.own = np.r_[
            0, 0, 0, SIZE / 2, SIZE / 2, 6 * DISTANCE * SIZE / 200, np.zeros(self.kinds)
        ]
        self.own = np.r_[self.own, np.zeros(len(self.names))]

    @property
    def shape(self):
        return self.own[6 : 6 + self.kinds]

    @property
    def expression(self):
        return self.own[6 + self.kinds :]

    def rest(self):
        return self.mean + np.tensordot(self.shape, self.shapes, 1)

    def places(self):
        return self.rest() + np.tensordot(self.expression, self.expressions, 1)

    def turned(self, places):
        return places @ Rotation.from_rotvec(self.own[:3]).as_matrix().T

    def project(self, places):
        return project(self.own, places)

    def normals(self, places):
        total = np.zeros_like(places)
        for part in self.triangles.values():
            a, b, c = (places[part[:, k]] for k in range(3))
            across = np.cross(b - a, c - a)
            for k in range(3):
                np.add.at(total, part[:, k], across)
        return total / np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-9)


def project(own, places):
    """Where the camera sees places of the model, in pixels of the cut photo."""
    turned = places @ Rotation.from_rotvec(own[:3]).as_matrix().T
    far = DISTANCE - turned[:, 2]
    return np.stack([own[3] + own[5] * turned[:, 0] / far, own[4] - own[5] * turned[:, 1] / far], 1)


def bend(model, corners, shares, targets, weights, expected, *, stiff=5.0, calm=5.0):
    """Moves the model's numbers until its spots meet the targets, as little as that needs.

    A spot is a point in a triangle: its three ``corners`` and each one's share."""
    base = (model.mean[corners] * shares[..., None]).sum(1)
    ways = np.concatenate([model.shapes, model.expressions])
    ways = np.stack([(way[corners] * shares[..., None]).sum(1) for way in ways])
    kinds = model.kinds
    held = np.r_[np.full(kinds, stiff), np.full(len(ways) - kinds, calm)]
    middle = np.r_[np.zeros(kinds), expected]
    w = weights[:, None]

    def places(own):
        return base + np.tensordot(own[6:], ways, 1)

    def miss(own):
        gap = (project(own, places(own)) - targets) * w
        return np.r_[gap.ravel(), held * (own[6:] - middle)]

    def slope(own):
        now, spots = miss(own), places(own)
        out = np.zeros((len(now), len(own)))
        for k in range(6):
            moved, step = own.copy(), 1e-4 * max(1, abs(own[k]))
            moved[k] += step
            out[:, k] = (miss(moved) - now) / step
        turn = Rotation.from_rotvec(own[:3]).as_matrix()
        turned, zoom = spots @ turn.T, own[5]
        far = DISTANCE - turned[:, 2]
        for k, way in enumerate(ways):
            d = way @ turn.T
            across = zoom * (d[:, 0] / far + turned[:, 0] * d[:, 2] / far**2)
            down = -zoom * (d[:, 1] / far + turned[:, 1] * d[:, 2] / far**2)
            out[: 2 * len(far), 6 + k] = (np.stack([across, down], 1) * w).ravel()
        out[2 * len(far) :, 6:] = np.diag(held)
        return out

    low = np.r_[np.full(6, -np.inf), np.full(kinds, -3.0), np.full(len(expected), -1e-3)]
    high = np.r_[np.full(6, np.inf), np.full(kinds, 3.0), np.full(len(expected), 1.0)]
    start = np.clip(model.own, low + 1e-6, high - 1e-6)
    found = least_squares(miss, start, slope, bounds=(low, high), max_nfev=40, x_scale="jac")
    model.own = found.x


def spots_under(model, places, points):
    """Which spot of the skin lies under each point of a picture: corners, shares, and how far off
    the skin the point is."""
    skin = model.triangles["face"]
    flat, depth = model.project(places), model.turned(places)[:, 2]
    a, b, c = (flat[skin[:, k]] for k in range(3))
    area = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    area[np.abs(area) < 1e-9] = 1e-9
    corners, shares = np.zeros((len(points), 3), int), np.zeros((len(points), 3))
    off = np.zeros(len(points))
    for i, (x, y) in enumerate(points):
        u = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / area
        v = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / area
        share = np.stack([u, v, 1 - u - v], 1)
        hit = np.where((share >= -1e-6).all(1))[0]
        if len(hit):
            nearest = hit[(depth[skin[hit]] * share[hit]).sum(1).argmax()]
            corners[i], shares[i] = skin[nearest], share[nearest]
        else:
            gap = np.linalg.norm(flat[skin].reshape(-1, 2) - [x, y], axis=1)
            corners[i], shares[i], off[i] = skin.ravel()[gap.argmin()], (1, 0, 0), gap.min()
    return corners, shares, off


def jaw_in(mask, points):
    """The jaw's outline in the photo, where face skin ends and neck begins."""
    skin = (mask.argmax(-1) == FACE_SKIN).astype(np.float32)
    skin = cv2.GaussianBlur(skin, (0, 0), 2) > 0.5
    middle = points[[1, 152]].mean(0) - [0, 10]
    edge = []
    for angle in np.radians(np.arange(190, 351, 4)):
        way, far = np.array([np.cos(angle), -np.sin(angle)]), 0.0
        while _inside(q := middle + way * far) and skin[int(q[1]), int(q[0])]:
            far += 0.5
        edge.append(middle + way * far)
    return np.array(edge)


def jaw_of(model, places, jaw):
    """The model's places that make its outline nearest to the photo's jaw, and which are usable."""
    turn = Rotation.from_rotvec(model.own[:3]).as_matrix()
    sight = places - turn.T @ [0, 0, DISTANCE]
    sight /= np.linalg.norm(sight, axis=1, keepdims=True)
    skin = np.unique(model.triangles["face"])
    skin = skin[(np.abs(model.mean[skin, 0]) < 7) & (places[skin, 1] > -9.5)]
    rim = skin[np.abs((model.normals(places)[skin] * sight[skin]).sum(1)) < 0.22]
    gaps = np.linalg.norm(model.project(places)[rim][None] - jaw[:, None], axis=2)
    return rim[gaps.argmin(1)], gaps.min(1) < 25


def _inside(q):
    return 0 <= q[0] < SIZE - 1 and 0 <= q[1] < SIZE - 1


def draw(model, face, look, folder):
    """The head as assets/head.js shows it, from where the photo was taken."""
    out, page = Path(folder) / "head.png", Path(folder) / "head.html"
    scripts = "".join(
        f"<script>{(ASSETS / name).read_text(encoding='utf-8')}</script>"
        for name in ("three.min.js", "head.js")
    )
    turn = Rotation.from_rotvec(model.own[:3]).as_matrix()
    # the turn holds the lean already, so the head itself must not lean again
    camera = {"turn": turn.tolist(), "x": model.own[3], "y": model.own[4], "zoom": model.own[5]}
    page.write_text(
        f"""<!doctype html><meta charset="utf-8"><style>body{{margin:0}}canvas{{display:block}}</style>
        <canvas></canvas>{scripts}<script>
        const T = THREE, C = {json.dumps(camera)}, S = {SIZE}, D = {DISTANCE};
        const renderer = new T.WebGLRenderer({{ canvas: document.querySelector("canvas"), antialias: true, preserveDrawingBuffer: true }});
        renderer.setSize(S, S); renderer.setClearColor("#969696");
        const scene = new T.Scene(), camera = new T.PerspectiveCamera((2 * Math.atan(S / 2 / C.zoom) * 180) / Math.PI, 1, 1, 300);
        camera.position.z = D; camera.setViewOffset(S, S, S / 2 - C.x, S / 2 - C.y, S, S);
        const sun = new T.DirectionalLight("#fff0df", 2.6); sun.position.set(-28, 38, 60); scene.add(sun);
        reflectRoom(renderer, scene);
        const head = new T.Group(), [a, b, c] = C.turn; head.matrixAutoUpdate = false;
        head.matrix.set(...a, 0, ...b, 0, ...c, 0, 0, 0, 0, 1);
        head.add(buildHead({json.dumps({**look, "head": {**face, "lean": 0}})}, {(ASSETS / "head-mesh.json").read_text()}).group);
        scene.add(head); renderer.render(scene, camera);
        </script>""",
        encoding="utf-8",
    )
    command = ["node", str(SCRIPTS / "picture.mjs"), str(page), str(out), f"{SIZE}x{SIZE}"]
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise FitError(f"drawing the head failed: {done.stderr.strip()[-600:]}")
    return cv2.cvtColor(cv2.imread(str(out)), cv2.COLOR_BGR2RGB)


def tones_of(model, places, photo, mask, points):
    """Skin tone and its blotches with the photo's light divided out, and the lips' colour."""
    light = (photo / 255) ** 2.2
    soft = cv2.GaussianBlur(light, (0, 0), 2)
    flat = model.project(places)
    at = np.clip(flat.round().astype(int), 0, SIZE - 1)
    normals = model.turned(model.normals(places))
    sure = cv2.GaussianBlur(mask[..., FACE_SKIN].astype(np.float32), (0, 0), 3)
    skin = np.unique(model.triangles["face"])
    seen = skin[(normals[skin, 2] > 0.25) & (sure[at[skin, 1], at[skin, 0]] > 0.75)]
    for outline in (LIPS, RIGHT_EYE, LEFT_EYE, RIGHT_BROW, LEFT_BROW):
        hull = cv2.convexHull(points[outline].astype(np.float32))
        seen = seen[
            [cv2.pointPolygonTest(hull, tuple(map(float, q)), True) < -4 for q in flat[seen]]
        ]
    if len(seen) < 200:
        raise FitError("too little of the face shows; use a photo without a mask or a hand on it")

    def lit(n):
        x, y, z = n.T
        return np.stack(
            [np.ones(len(n)), x, y, z, x * y, y * z, 3 * z**2 - 1, x * z, x**2 - y**2], 1
        )

    colour = soft[at[seen, 1], at[seen, 0]]
    bright = colour @ [0.21, 0.72, 0.07]
    basis, trust = lit(normals[seen]), np.ones(len(seen))
    for _ in range(20):  # spots that are dark for another reason, such as a cast shadow, count less
        how = np.linalg.lstsq(basis * trust[:, None], bright * trust, rcond=None)[0]
        trust = 1 / (1 + ((bright - basis @ how) / 0.05) ** 2)
    own = colour / np.clip(basis @ how, 0.04, None)[:, None]
    middle = np.median(own, 0)

    # Both halves of a face are alike, so the lit one fills in for the other.
    uv = model.uv[seen]
    uv, own = np.vstack([uv, np.c_[1 - uv[:, 0], uv[:, 1]]]), np.vstack([own, own])
    across = 32
    x, y = np.meshgrid((np.arange(across) + 0.5) / across, 1 - (np.arange(across) + 0.5) / across)
    cells = np.stack([x.ravel(), y.ravel()], 1)
    near = np.exp(-((cells[:, None] - uv[None]) ** 2).sum(-1) / (2 * 0.022**2))
    grid = (near @ own + middle * 4) / (near.sum(1, keepdims=True) + 4) / middle
    edge = np.minimum(cells, 1 - cells).min(1)
    keep = np.clip(edge / 0.16, 0, 1)  # plain at the border, so no seam shows on the scalp
    ears = (np.abs(cells[:, 0] - 0.5) > 0.36) & (np.abs(cells[:, 1] - 0.56) < 0.16)
    keep[ears] = 1
    grid = 1 + (grid ** (1 / 2.2) - 1) * 0.8 * keep[:, None]

    # A photo's lamps and white balance tint the skin, so its hue is pulled most of the way to
    # daylight's, which is redder the darker the skin.
    luma = np.array([0.21, 0.72, 0.07])
    hue = middle / (middle @ luma)
    level = np.percentile(bright, 75)
    pale = np.clip((level - 0.08) / 0.3, 0, 1)
    daylight = pale * np.array([1.47, 0.89, 0.67]) + (1 - pale) * np.array([2.1, 0.74, 0.32])
    tone = level * (0.35 * hue + 0.65 * daylight)
    tone = np.clip(tone, 0.02, 0.8)
    lower = [17, 84, 314, 405, 181]
    lips = np.median([soft[int(points[i, 1]), int(points[i, 0])] for i in lower], 0)
    lips = 0.4 * lips / (lips @ luma) + 0.6 * np.array([2.35, 0.64, 0.61])  # as with the skin
    lips = lips * (tone @ luma) * 0.55
    return grid, tone, np.clip(lips, 0, 1)


def hair_of(model, rest, places, mask):
    """The hair's shape: how far it stands off the skull all round, how low it falls on the forehead,
    and where it parts."""
    hair = mask[..., HAIR] > 0.5
    flat = model.project(places)
    skin = np.unique(np.concatenate([model.triangles["face"], model.triangles["back"]]))
    ear = (np.abs(rest[:, 0]) > 7.1) & (rest[:, 1] < 6.5)
    skull = np.zeros((SIZE, SIZE), np.uint8)
    for part in ("back", "face"):
        for triangle in model.triangles[part]:
            if not ear[triangle].any():
                cv2.fillConvexPoly(skull, flat[triangle].round().astype(np.int32), 1)
    middle = model.project(np.array([[0, 6.0, 0]]))[0]

    def reach(shape, angle):
        way, last = np.array([np.cos(angle), -np.sin(angle)]), 0.0
        for far in np.arange(20, SIZE * 0.6, 0.5):
            if _inside(q := middle + way * far) and shape[int(q[1]), int(q[0])]:
                last = far
        return last

    around = np.radians(np.arange(0, 181, 12))
    cm = DISTANCE / model.own[5]
    stand = [max(0.3, (reach(hair, a) - reach(skull, a)) * cm) for a in around]

    columns, low = np.arange(-7, 7.01, 0.5), []
    front = skin[(rest[skin, 2] > 1) & (rest[skin, 1] > 2) & ~ear[skin]]
    for x in columns:
        column = front[np.abs(rest[front, 0] - x) < 0.6]
        column = column[np.argsort(rest[column, 1])]
        found = [v for v in column if _inside(flat[v]) and hair[int(flat[v][1]), int(flat[v][0])]]
        low.append(rest[found[0], 1] if found else np.nan)
    low = np.array(low)
    known = ~np.isnan(low)
    if not known.any():  # nobody's hairline shows: bald, or under a hat
        return stand, [10.6] * len(columns), 0.0, False
    low = np.interp(columns, columns[known], low[known])
    inner = np.abs(columns) < 4
    highest = columns[inner][low[inner] > low[inner].max() - 0.4]
    return stand, low.tolist(), float(highest.mean()), bool(hair.mean() > 0.02)


def gaze_of(model, points):
    """Each eyeball's middle and size, and how it is turned so its iris is where the photo's is."""
    places = model.eyes + np.tensordot(model.shape, model.eye_shapes, 1)
    out = []
    for ball, iris in zip(np.split(places, 2), IRISES):
        sums = np.linalg.lstsq(np.c_[2 * ball, np.ones(len(ball))], (ball**2).sum(1), rcond=None)[0]
        middle, size = sums[:3], np.sqrt(sums[3] + (sums[:3] ** 2).sum())

        def miss(turn):
            yaw, pitch = turn
            way = [np.sin(yaw) * np.cos(pitch), -np.sin(pitch), np.cos(yaw) * np.cos(pitch)]
            seen = model.project((middle + size * np.array(way))[None])[0]
            return ((seen - points[iris]) ** 2).sum()

        turn = np.clip(minimize(miss, [0, 0.1], method="Nelder-Mead").x, -0.45, 0.45)
        out.append([round(float(v), 3) for v in (*middle, size, *turn)])
    return out


def traits_of(model, corners, shares):
    """A caricature pushes what is unusual, so each size is told against how much people differ in it."""

    def sizes(shape):
        places = model.mean + np.tensordot(shape, model.shapes, 1)
        p = (places[corners] * shares[..., None]).sum(1)

        def far(a, b):
            return np.linalg.norm(p[a] - p[b])

        def rise(inner, outer):
            return (p[outer][1] - p[inner][1]) / abs(p[outer][0] - p[inner][0])

        low = places[(np.abs(places[:, 1] - p[61][1]) < 0.6) & (np.abs(places[:, 0]) < 7.6)]
        ears = places[(np.abs(places[:, 1] - 1) < 3) & (np.abs(places[:, 2]) < 3)]
        return np.array(
            [
                far(10, 152),
                np.ptp(low[:, 0]),
                np.abs(ears[:, 0]).max(),
                far(33, 133) + far(362, 263),
                far(159, 145) + far(386, 374),
                far(133, 362),
                rise(133, 33) + rise(362, 263),
                far(105, 159) + far(334, 386),
                rise(107, 70) + rise(336, 300),
                far(98, 327),
                p[4][2] - (p[205][2] + p[425][2]) / 2,
                far(61, 291),
                far(0, 13) + far(14, 17),
            ]
        )

    random = np.random.default_rng(0)
    people = np.std([sizes(0.6 * random.normal(size=model.kinds)) for _ in range(150)], 0)
    apart = (sizes(model.shape) - sizes(np.zeros(model.kinds))) / people
    return dict(zip(TRAITS, apart.round(2).tolist()))


def outline_of(model):
    """The drawn head must have the person's own shape, a little overdone, without the model's features."""
    middle = np.array([0, 3.0, 0.5])

    def distances(places):
        keep = places[(np.abs(places[:, 0]) < 7.1) | (places[:, 1] > 6.8) | (places[:, 2] > 3.5)]
        keep = keep[(keep[:, 1] > -8.5) & ((keep[:, 1] > -3) | (keep[:, 2] > 2))] - middle
        far = np.linalg.norm(keep, axis=1)
        turn = ((np.arctan2(keep[:, 0], keep[:, 2]) / np.pi + 1) / 2 * AROUND).round().astype(int)
        rise = ((np.arcsin(keep[:, 1] / far) / np.pi + 0.5) * (UPWARD - 1)).round().astype(int)
        grid = np.zeros((UPWARD, AROUND))
        np.maximum.at(grid, (rise, turn % AROUND), far)
        for step in range(24):  # fills the gaps, then evens it out
            near = [np.roll(grid, k, 1) for k in (-1, 0, 1)]
            near += [np.vstack([grid[1:], grid[-1:]]), np.vstack([grid[:1], grid[:-1]])]
            near = np.stack(near)
            known = np.maximum((near > 0).sum(0), 1)
            grid = np.where((grid == 0) | (step > 20), near.sum(0) / known, grid)
        return grid

    average, own = distances(model.mean), distances(model.rest())
    return np.round(own + 0.8 * (own - average), 2).tolist()


def text(array):
    return base64.b64encode(np.ascontiguousarray(array).tobytes()).decode()


def hex_of(linear):
    r, g, b = (np.clip(linear, 0, 1) ** (1 / 2.2) * 255).round().astype(int)
    return f"#{r:02x}{g:02x}{b:02x}"


def measured(model, photo, mask, points):
    """What the page draws, and the look's fields a photo settles."""
    rest, places = model.rest(), model.places()
    corners, shares, _ = spots_under(model, places, points)
    spots = (model.uv[corners] * shares[..., None]).sum(1)
    grid, tone, lips = tones_of(model, places, photo, mask, points)
    stand, fringe, parting, has_hair = hair_of(model, rest, places, mask)
    unit = float(np.abs(rest).max() / 32767)
    face = {
        "version": HEAD_VERSION,
        "places": text((rest / unit).round().astype("i2")),
        "unit": unit,
        "lean": round(float(model.own[0]), 3),
        "eyes": gaze_of(model, points),
        "self": {k: round(max(0.0, float(v)), 3) for k, v in zip(model.names, model.expression)},
        "spots": spots.round(4).tolist(),
        "tones": text(np.clip(grid * 128, 0, 255).round().astype("u1")),
        "stand": np.round(stand, 2).tolist(),
        "fringe": np.round(fringe, 2).tolist(),
        "parting": round(parting, 2),
        "outline": outline_of(model),
        "traits": traits_of(model, corners, shares),
    }
    light = (photo / 255) ** 2.2
    strands = light[mask[..., HAIR] > 0.85] if has_hair else np.array([tone * 0.2])
    hair = np.median(strands, 0)
    iris = iris_of(light, points)
    look = {
        "skin": hex_of(tone),
        "eyes": {"color": hex_of(iris * 1.5)},  # the lids shade it in the photo, and will again
        "mouth": {"color": hex_of(lips)},
        "brows": {"color": hex_of(hair * 0.55)},
        "hair": {
            "color": hex_of(hair),
            "top": "none" if not has_hair else "swept" if min(fringe[8:21]) > 9.6 else "parted",
        },
    }
    return face, look


def iris_of(light, points):
    """The iris beside the pupil, left and right of it: above and below the lids may cover it."""
    beside = [points[i] + 0.65 * (points[i + side] - points[i]) for i in IRISES for side in (1, 3)]
    colour = np.median([light[int(y), int(x)] for x, y in beside], 0)
    return 0.75 * colour + 0.25 * colour.mean() * np.array(
        [1.3, 0.95, 0.75]
    )  # few pixels, so careful


def fit(photo, rounds, say=print):
    detector = Detector()
    photo = cut(read_photo(photo), detector)
    points, scores = detector.look(photo)
    mask = detector.mask(photo)

    model = Model()
    expected = np.array(
        [
            scores.get(
                SCORES[n],
                (scores.get(SCORES[n] + "Left", 0) + scores.get(SCORES[n] + "Right", 0)) / 2,
            )
            for n in model.names
        ]
    )
    marks = model.landmarks[:, None]
    weights = 0.8 * np.r_[np.full(17, 0.15), np.full(10, 0.3), np.ones(41)]
    bend(model, marks, np.ones((68, 1)), points[START], weights, expected, stiff=6, calm=20)

    turned = abs(np.degrees(Rotation.from_rotvec(model.own[:3]).as_euler("YXZ")[0]))
    if turned > MOST_TURNED:
        raise FitError(f"the head is turned by {turned:.0f} degrees; use a photo from the front")

    # The look in the mirror: draw the head, see where the detector finds its points, bend again.
    weights = np.full(len(points), 0.8)
    weights[OVAL] = 0.15  # the detector guesses these; the jaw's own outline is better
    weights[RIGHT_BROW + LEFT_BROW] = 0.3
    weights[RIGHT_EYE + LEFT_EYE] = 3  # a millimetre here is another person
    weights[468:] = 0
    jaw = jaw_in(mask, points)
    best = (np.inf, None)
    with tempfile.TemporaryDirectory(prefix="face-") as folder:
        for turn in range(rounds + 1):
            face, look = measured(model, photo, mask, points)
            bald = complete({**look, "hair": {**look["hair"], "top": "none"}})
            seen, _ = detector.look(draw(model, face, bald, folder))
            rim, usable = jaw_of(model, model.places(), jaw)
            gap = np.linalg.norm(seen - points, axis=1).mean()
            chin = np.linalg.norm(model.project(model.places())[rim] - jaw, axis=1)[usable].mean()
            say(f"round {turn}\tpoints {gap:.1f} px off\tjaw {chin:.1f} px off")
            if gap + chin < best[0]:
                best = (gap + chin, model.own.copy())
            if turn == rounds:
                break
            corners, shares, off = spots_under(model, model.places(), seen)
            bend(
                model,
                np.vstack([corners, np.repeat(rim[:, None], 3, 1)]),
                np.vstack([shares, np.tile([1.0, 0, 0], (len(rim), 1))]),
                np.vstack([points, jaw]),
                np.r_[np.where(off > 4, 0, weights), usable * 2.0],
                expected,
            )
    model.own = best[1]
    return measured(model, photo, mask, points)


def fit_named(photo, rounds):
    """Several photos are measured at once, so every line must say which one it is about."""
    try:
        return fit(photo, rounds, lambda line: print(f"{photo.name}\t{line}"))
    except FitError as exc:
        raise FitError(f"{photo.name}: {exc}") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("photo", type=Path, help="one person, seen from the front")
    parser.add_argument(
        "more", type=Path, nargs="*", help="more photos of them, for features one photo gets wrong"
    )
    parser.add_argument(
        "--out", type=Path, default="look.json", help="the look; head.json goes beside it"
    )
    parser.add_argument("--rounds", type=int, default=5, help="how often to draw and correct")
    args = parser.parse_args(argv)
    try:
        before = json.loads(args.out.read_text()) if args.out.exists() else {}
        photos = [args.photo, *args.more]
        with ThreadPoolExecutor(3) as pool:
            (face, look), *others = pool.map(lambda photo: fit_named(photo, args.rounds), photos)
        seen = [face["traits"], *(other["traits"] for other, _ in others)]
        face["traits"] = {
            name: round(float(np.median([t[name] for t in seen])), 2) for name in TRAITS
        }
    except (FitError, OSError, ValueError) as exc:
        print(f"face: error: {exc}", file=sys.stderr)
        return 1
    args.out.with_name(HEAD_FILE).write_text(json.dumps(face, separators=(",", ":")) + "\n")
    args.out.write_text(json.dumps(merged(before, look), indent=2) + "\n")
    print(f"look\t{args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
