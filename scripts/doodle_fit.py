# /// script
# requires-python = ">=3.12"
# dependencies = ["mediapipe==1.5.0", "numpy==2.5.5", "scipy==1.18.1"]
# ///
"""Measure a face in a photo, so that the doodle assets/doodle.js draws is that person.

Usage:
    uv run --script scripts/doodle_fit.py PHOTO [--out DOODLE.json]

doodle.py fit runs this; it is a separate script so that doodle.py stays stdlib only and uv installs
MediaPipe into its own cached environment. The photo is read here, on this computer, and goes
nowhere: what is written are points, lines and colours. Settings that are there already and that a
photo doesn't settle, such as the kind of clothes, are kept.

Every face is brought to one frame: upright, the chin at y = 178, and the face (not the hair)
always the same size. What is unusual about it is made a little stronger, as a caricaturist would.
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates

from doodle import FACE_FILE, FACE_VERSION
from face_detector import Detector, FitError, fetch, read_photo

HAIR, FACE_SKIN, CLOTHES, THINGS = 1, 3, 4, 5  # what the segmenter calls them; glasses are things
MIN_FACE_PX = 120
MOST_TURNED = 20  # degrees; beyond it the far eye and mouth corner are hidden, and are drawn wrong
SIZE = 900  # the photo is brought to this many pixels on its longer side
FACE_SIZE, CHIN_Y = 251, 178
STRONGER = 0.35  # how much further a feature goes from the average face than it really does
SURE_BEARD, FULL_BEARD = 0.5, 1.0

# The left one in the photo first; outer to inner, so that both sides mirror each other.
UPPER_LID = (
    [33, 246, 161, 160, 159, 158, 157, 173, 133],
    [263, 466, 388, 387, 386, 385, 384, 398, 362],
)
LOWER_LID = (
    [33, 7, 163, 144, 145, 153, 154, 155, 133],
    [263, 249, 390, 373, 374, 380, 381, 382, 362],
)
BROW_TOP = ([70, 63, 105, 66, 107], [300, 293, 334, 296, 336])
BROW_FOOT = ([46, 53, 52, 65, 55], [276, 283, 282, 295, 285])
NOSTRILS = [129, 98, 97, 2, 326, 327, 358]
BRIDGE = [193, 122, 174, 198]
MOUTH = [61, 0, 291, 17]  # corner, top, corner, bottom
CHIN = 152
OVAL = [
    127, 234, 93, 132, 58, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397, 288,
    361, 323, 454, 356,
]  # fmt: skip
# Patches of skin: no beard reaches the first ones, whiskers grow on the others.
UNDER_EYES = ([118, 101, 36, 205, 50, 117], [347, 330, 266, 425, 280, 346])
FOREHEAD = ([109, 108, 107, 66, 105, 104], [338, 337, 336, 296, 334, 333])
WHISKERS = {
    "lip": ([97, 2, 326, 391, 393, 267, 0, 37, 167, 165],),
    "chin": ([18, 83, 182, 194, 32, 208, 199, 428, 262, 418, 406, 313],),
    "jaw": (
        [58, 172, 136, 150, 169, 135, 138, 215],
        [288, 397, 365, 379, 394, 364, 367, 435],
    ),
}


class Frame:
    """Where a place in the photo is in the drawing, and back."""

    def __init__(self, points):
        left, right = (points[lid].mean(0) for lid in UPPER_LID)
        tilt = np.arctan2(right[1] - left[1], right[0] - left[0])
        cos, sin = np.cos(tilt), np.sin(tilt)
        self.upright = np.array([[cos, -sin, 0], [sin, cos, 0], [0, 0, 1]])
        turned = points @ self.upright
        wide = np.ptp(turned[OVAL, 0])
        tall = turned[CHIN, 1] - turned[BROW_TOP[0] + BROW_TOP[1], 1].mean()
        self.scale = FACE_SIZE / np.sqrt(wide * tall)
        middle = (turned[OVAL[0], 0] + turned[OVAL[-1], 0]) / 2
        self.chin = np.array([middle, turned[CHIN, 1], 0])

    def drawn(self, places):
        flat = places.shape[1] == 2
        full = np.c_[places, np.zeros(len(places))] if flat else places
        out = (full @ self.upright - self.chin) * self.scale + [0, CHIN_Y, 0]
        return out[:, :2] if flat else out

    def photo(self, places):
        full = np.c_[places, np.zeros(len(places))] - [0, CHIN_Y, 0]
        return ((full / self.scale + self.chin) @ self.upright.T)[:, :2]


def average_face():
    """The detector ships the mean face it was built on; only against it is a face unusual."""
    with zipfile.ZipFile(fetch("face_landmarker.task")) as bundle:
        raw = bundle.read("geometry_pipeline_metadata_landmarks.binarypb")
    start = raw.index(b"\x1d")  # 468 points of x, y, z, u, v, each float behind its tag byte
    floats = np.frombuffer(raw[start : start + 468 * 25], np.dtype([("tag", "u1"), ("v", "<f4")]))
    return floats["v"].reshape(468, 5)[:, :3] * [1, -1, 1]


def laid_onto(places, target):
    """The average face, turned and scaled onto this one, so that only its shape differs."""
    a, b = places - places.mean(0), target - target.mean(0)
    u, s, v = np.linalg.svd(a.T @ b)
    mirror = np.diag([1, 1, np.sign(np.linalg.det(u @ v))])
    size = np.trace(mirror @ np.diag(s)) / (a**2).sum()
    return a @ (u @ mirror @ v) * size + target.mean(0)


def sample(picture, places):
    return map_coordinates(picture, [places[:, 1], places[:, 0]], order=1)


def find_jaw(points, lab, frame):
    """The detector guesses the jaw and runs inside a strong one; the picture shows its real edge."""
    line = points[OVAL, :2]
    along = np.gradient(gaussian_filter1d(line, 1, axis=0), axis=0)
    out = np.c_[along[:, 1], -along[:, 0]] / np.hypot(*along.T)[:, None]
    out *= np.sign((out * (line - [0, 40])).sum(1))[:, None]
    reach = np.arange(-8, 23.0)
    soft = [gaussian_filter(lab[..., channel], 2) for channel in range(3)]
    edge = np.zeros((len(line), len(reach)))
    for i, place in enumerate(line):
        ray = frame.photo(place + out[i] * np.arange(-14, 29.0)[:, None])
        seen = np.stack([sample(channel, ray) for channel in soft], 1)
        edge[i] = np.linalg.norm(seen[8:-4] - seen[4:-8], axis=1)[: len(reach)]
    strong = np.percentile(edge, 90) + 1e-6
    edge = np.minimum(edge, strong) / strong - (reach / 40) ** 2
    # The strongest line from ear to ear that never jumps.
    jump = -(((reach[:, None] - reach[None]) / 5) ** 2)
    best, came_from = edge[0], []
    for row in edge[1:]:
        ways = best[:, None] + jump
        came_from.append(ways.argmax(0))
        best = ways.max(0) + row
    path = [int(best.argmax())]
    for step in reversed(came_from):
        path.append(int(step[path[-1]]))
    move = gaussian_filter1d(reach[path[::-1]], 1.2)
    points[OVAL, :2] += out * ((move + move[::-1]) / 2)[:, None]


def patch(shape, places):
    """The middle of an area, clear of its rim."""
    middle, mask = places.mean(0), np.zeros(shape[:2], "uint8")
    cv2.fillPoly(mask, [np.int32(middle + (places - middle) * 0.85)], 1)
    return mask > 0


def find_beard(image, lab, points, scale):
    """Whiskers are skin to the segmenter; they give themselves away by their texture and by the
    colour the skin loses, or in a red beard gains. Returns the style and the colour."""
    fine = lab[..., 0] - gaussian_filter(lab[..., 0], 3.6 / scale)

    def look(ids):
        area = patch(image.shape, points[ids, :2])
        return np.median(lab[area], 0), fine[area].std(), area

    bare = [look(ids) for ids in UNDER_EYES]
    calm = min(texture for _, texture, _ in bare)
    score, areas = {}, {}
    for name, parts in WHISKERS.items():
        found = []
        for i, ids in enumerate(parts):
            tone, texture, area = look(ids)
            skin = bare[i][0] if len(parts) == 2 else (bare[0][0] + bare[1][0]) / 2
            lost = 1 - np.hypot(*tone[1:]) / max(np.hypot(*skin[1:]), 1)
            darker = (skin[0] - tone[0]) / max(skin[0], 1)
            colour = lost * 1.2 if lost > 0 else max(0, -lost - 0.55) * 1.7
            found.append(colour + max(0, darker - 0.3) * 0.8 + max(0, texture - calm - 2.2) * 0.12)
            areas.setdefault(name, []).append(area)
        score[name] = np.mean(found)
    if score["lip"] <= SURE_BEARD:
        return "none", None
    style = "moustache"
    if score["jaw"] > FULL_BEARD:
        style = "full"
    elif score["chin"] > 0.4:
        style = "goatee"
    grown = [*areas["lip"], *(areas["chin"] if style != "moustache" else [])]
    grown += areas["jaw"] if style == "full" else []
    area = np.any(grown, 0)
    pixels, vivid = image[area], np.hypot(*lab[area][:, 1:].T)
    # Skin shines through: the pixels with the least colour are the hair itself, except a red one.
    hairs = pixels[vivid < np.percentile(vivid, 30)]
    if np.hypot(*np.median(lab[area], 0)[1:]) >= 24:
        tone = np.percentile(pixels, 30, axis=0)
    elif np.percentile(vivid, 15) < 9 and np.percentile(hairs, 80) > 125:
        tone = np.percentile(hairs, 65, axis=0)  # grey, with the shadows between left out
    else:
        tone = np.median(hairs, 0)
    grey = tone.mean() > 105
    return style, blend(tone, (226, 224, 220) if grey else (26, 16, 12), 0.5 if grey else 0.32)


def find_glasses(image, points, things, frame):
    """The rims as they are in the photo: from the middle of each eye outwards to the frame."""
    angles = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    reach, soft = np.arange(15, 78.0), gaussian_filter(things, 1.2)
    rims, sure, tones, thick, middles, rays = [], [], [], [], [], []
    for side, upper, lower in zip((-1, 1), UPPER_LID, LOWER_LID):
        middle = points[upper + lower, :2].mean(0) + [side * 2, 7]
        ray = np.stack([side * np.cos(angles), np.sin(angles)], 1)
        places = frame.photo((middle + ray[:, None] * reach[None, :, None]).reshape(-1, 2))
        seen = sample(soft, places).reshape(len(angles), -1)
        top = seen.max(1)
        # The first line met is the rim; a stronger one further out is the bridge or the hinge.
        first = (seen > np.maximum(0.55 * top, 0.1)[:, None]).argmax(1)
        at = np.array([f + seen[i, f : f + 7].argmax() for i, f in enumerate(first)])
        rims.append(reach[at])
        sure.append(np.clip((top - 0.12) / 0.3, 0, 1))
        clear = top > 0.35
        thick += (seen > 0.5 * top[:, None])[clear].sum(1).tolist()
        spots = places.reshape(len(angles), -1, 2)[np.arange(len(angles)), at][clear]
        tones += [
            image[int(y), int(x)] for x, y in np.clip(spots, 0, np.array(soft.shape)[::-1] - 1)
        ]
        middles.append(middle)
        rays.append(ray)
    good = np.max(sure, 0) > 0.3
    if good.mean() < 0.5 or not thick:
        return None
    # Both lenses are one shape, mirrored, so each helps where the other can't be seen.
    share = np.array(sure) + 1e-3
    radius = (np.array(rims) * share).sum(0) / share.sum(0)
    radius = np.interp(angles, angles[good], radius[good], period=2 * np.pi)
    radius = np.median([np.roll(radius, shift) for shift in (-2, -1, 0, 1, 2)], 0)
    radius = gaussian_filter1d(radius, 1.1, mode="wrap")[:, None]
    tone = np.percentile(tones, 35, axis=0)
    dark = tone.mean() < 110
    return {
        "rims": [middle + ray * radius for middle, ray in zip(middles, rays)],
        "thick": float(np.median(thick)),
        "color": blend(tone, (21, 19, 26) if dark else (74, 66, 56), 0.35 if dark else 0.4),
    }


def split_outline(mask, frame):
    """The hair's outline in two lines from sideburn to sideburn: round the head, over the face."""
    rings = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
    ring = frame.drawn(max(rings, key=len)[:, 0].astype(float))
    steps = np.hypot(*np.diff(np.r_[ring, ring[:1]], axis=0).T)
    way = np.r_[0, np.cumsum(steps)]
    even = np.linspace(0, way[-1], int(way[-1] / 4), endpoint=False)
    ring = np.stack([np.interp(even, way, np.r_[ring[:, k], ring[0, k]]) for k in (0, 1)], 1)
    fine, broad = (gaussian_filter1d(ring, blur, axis=0, mode="wrap") for blur in (1.6, 7))
    left, right = (
        np.where(side, fine[:, 1], -1e9).argmax() for side in (fine[:, 0] < -40, fine[:, 0] > 40)
    )
    fine, broad, turn = (
        np.roll(fine, -left, 0),
        np.roll(broad, -left, 0),
        (right - left) % len(ring),
    )
    ways = [(line[: turn + 1], np.r_[line[turn:], line[:1]][::-1]) for line in (fine, broad)]
    over = int(ways[0][0][:, 1].min() > ways[0][1][:, 1].min())
    outer, inner, calm = ways[0][over], ways[0][1 - over], ways[1][1 - over]
    # Locks at the forehead are what one recognises, so they are drawn longer than they are.
    locks = np.clip(inner - calm, [-9, -12], [9, 12]) * [1.1, 1.2]
    return outer[::2], (inner + locks)[::2]


def comb(mask, light, scale, frame):
    """Lines that follow the way the hair really lies, the clearest ones first."""
    soft = gaussian_filter(light, 1.2)
    down, across = np.gradient(soft)
    xx, yy, xy = (gaussian_filter(v * mask, 7) for v in (across**2, down**2, across * down))
    angle = 0.5 * np.arctan2(2 * xy, xx - yy) + np.pi / 2
    clear = np.hypot(xx - yy, 2 * xy) / (xx + yy + 1e-6)
    shine = soft - gaussian_filter(soft, 14)
    inside = cv2.erode(mask, np.ones((3, 3)), iterations=int(5 / scale))
    height, width = mask.shape
    ys, xs = np.nonzero(inside)
    order = np.random.default_rng(3).permutation(len(xs))
    order = order[np.argsort(-(clear * np.abs(shine))[ys, xs][order], kind="stable")]
    used, strokes = np.zeros_like(mask), []

    def walk(start, sign):
        place, heading, run = start.copy(), None, []
        for _ in range(int(48 / scale)):
            x, y = np.round(place).astype(int)
            if not (0 <= x < width and 0 <= y < height) or not inside[y, x] or used[y, x]:
                break
            step = np.array([np.cos(angle[y, x]), np.sin(angle[y, x])])
            if heading is None:
                heading = step * sign
            else:
                heading = 0.88 * heading + 0.12 * step * (1 if step @ heading >= 0 else -1)
            heading /= np.hypot(*heading)
            place = place + 2 * heading
            run.append(place.copy())
        return run

    for i in order:
        if len(strokes) > 46:
            break
        if used[ys[i], xs[i]]:
            continue
        start = np.array([xs[i], ys[i]], float)
        line = np.array([*walk(start, -1)[::-1], start, *walk(start, 1)])
        if len(line) * 2 * scale < 44:
            continue
        for x, y in line.astype(int):
            cv2.circle(used, (int(x), int(y)), int(9.5 / scale), 1, -1)
        smooth = frame.drawn(gaussian_filter1d(line, 3, axis=0))[::4]
        strokes.append({"d": tidy(smooth), "light": bool(sample(shine, line).mean() > 0)})
    return strokes


def find_hair(image, lab, mask, frame):
    """The hair's lines and colour; (None, None) for a bald head."""
    hair = (gaussian_filter(mask, 2) > 0.5).astype("uint8")
    count, labels, stats, _ = cv2.connectedComponentsWithStats(hair)
    if count < 2 or stats[1:, 4].max() * frame.scale**2 < 6000:
        return None, None
    hair = (labels == 1 + stats[1:, 4].argmax()).astype("uint8")
    outer, inner = split_outline(hair, frame)
    pixels = image[cv2.erode(hair, np.ones((3, 3)), iterations=int(5 / frame.scale)) > 0]
    tone, bright = np.median(pixels, 0), np.percentile(pixels, 72, axis=0)
    vivid = float(np.clip((np.ptp(tone) - 42) / 20, 0, 1))  # red and blond look dark in the median
    dark = 0 if tone.mean() > 95 else 0.42 - 0.34 * vivid
    colour = blend(tone + (bright - tone) * vivid, (21, 16, 15), dark)
    strokes = comb(hair, lab[..., 0], frame.scale, frame)
    return {"outer": tidy(outer), "inner": tidy(inner), "strokes": strokes}, colour


def find_ears(points, skin, hair, frame):
    """Skin beside the face line between eyes and mouth; None for an ear under the hair."""
    ears = []
    eye_y = points[UPPER_LID[0], 1].mean()
    heights = np.arange(eye_y - 30, points[MOUTH[0], 1] + 6, 3)
    outwards = np.arange(60, 210.0)
    middle = len(OVAL) // 2
    for side, jaw in ((-1, points[OVAL[: middle + 1]]), (1, points[OVAL[middle:]][::-1])):
        face = np.interp(heights, jaw[:, 1], np.abs(jaw[:, 0]))
        rows = [np.c_[outwards * side, np.full(len(outwards), y)] for y in heights]
        on = np.array([sample(skin, frame.photo(row)) > 0.5 for row in rows])
        edge = np.where(on.any(1), outwards[len(outwards) - 1 - on[:, ::-1].argmax(1)], 0)
        beside = (edge - face > 9) & (edge - face < 60)
        if beside.sum() < 5 or covered(hair, side):
            ears.append(None)
            continue
        top = max(
            heights[beside][0],
            points[UPPER_LID[(side + 1) // 2] + LOWER_LID[(side + 1) // 2], 1].mean() - 16,
        )
        foot = heights[beside][-1]
        out = min(38, (edge - face)[beside].max() * 1.12)
        base = float(np.interp((top + foot) / 2, heights, face))
        ears.append(
            {
                k: round(float(v), 1)
                for k, v in zip(("x", "top", "foot", "out"), (base, top, foot, out))
            }
        )
    return ears


def covered(hair, side):
    """Long hair hangs beside the face, further out than any ear."""
    return (
        bool(hair) and hangs(hair) and any(x * side > 138 for x, y in hair["outer"] if -20 < y < 50)
    )


def hangs(hair):
    return max(y for _, y in hair["outer"]) > 30


def skin_colour(image, lab, points):
    """Light skin is a tint on paper; the darker it is, the more it is its own colour."""
    halves = [
        patch(image.shape, points[cheek, :2]) | patch(image.shape, points[brow, :2])
        for cheek, brow in zip(UNDER_EYES, FOREHEAD)
    ]
    lit = max(np.median(lab[half][:, 0]) for half in halves)  # the other half shows the shadow
    spots = points[[50, 280, 205, 425, 151, 9], :2].astype(int)
    tone = np.median([image[y, x] for x, y in spots], 0)
    deep = float(np.clip((73 - lit) / 16, 0, 1))
    return blend((255, 247, 233), tone * (1 - 0.3 * deep), 0.145 + 0.855 * min(1, deep * 2.2))


def cloth_colours(image, mask, frame):
    """The colour at the shoulders, and the one at the neck, where a blazer shows what is under it."""
    ys, xs = np.nonzero(mask > 0.6)
    if len(ys) < 400:
        return {}
    across, pixels = np.abs(frame.drawn(np.c_[xs, ys].astype(float))[:, 0]), image[ys, xs]

    def tone(where):
        return np.median(pixels[where] if where.sum() > 200 else pixels, 0)

    outer, inner = tone(across > 150), tone(across < 60)
    light = outer @ [0.3, 0.59, 0.11]
    if light >= 70:
        colour = blend(outer, (255, 253, 248), 0.25 if light > 170 else 0.06)
    elif np.ptp(outer) > 25:
        colour = blend(outer * 1.45, (66, 74, 90), 0.12)
    else:  # black cloth would swallow the lines on it
        colour = blend(outer, (66, 74, 90), 0.6)
    return {"color": colour, "inner": blend(inner, (255, 253, 248), 0.2)}


def blend(a, b, share):
    mixed = np.clip(np.array(a, float) * (1 - share) + np.array(b, float) * share, 0, 255)
    return "#" + "".join(f"{round(v):02x}" for v in mixed)


def tidy(places):
    return np.round(places, 1).tolist()


def fit(photo):
    """(the face as points and lines, the colours and shapes that can be changed by hand)"""
    image = read_photo(photo)
    size = SIZE / max(image.shape[:2])
    how = cv2.INTER_AREA if size < 1 else cv2.INTER_CUBIC
    image = cv2.resize(image, None, fx=size, fy=size, interpolation=how)
    height, width = image.shape[:2]
    detector = Detector()
    found = detector.found(image).face_landmarks[0]
    raw = np.array([[p.x * width, p.y * height, -p.z * width] for p in found])
    turned = np.degrees(np.arctan2(*(raw[OVAL[-1]] - raw[OVAL[0]])[[2, 0]]))
    if abs(turned) > MOST_TURNED:
        raise FitError(
            f"the head is turned by {abs(turned):.0f} degrees; use a photo from the front"
        )
    if np.ptp(raw[OVAL, 1]) / size < MIN_FACE_PX / 2:
        raise FitError("the face is too small; use a photo with a larger one")
    masks = cv2.resize(detector.mask(image), (width, height), interpolation=cv2.INTER_CUBIC)
    lab = cv2.cvtColor(image.astype("float32") / 255, cv2.COLOR_RGB2LAB)

    frame = Frame(raw)
    points = frame.drawn(raw)
    points[:, 2] -= points[OVAL, 2].mean()
    find_jaw(points, cv2.cvtColor(image, cv2.COLOR_RGB2LAB).astype(float), frame)
    beard, beard_colour = find_beard(image, lab, raw, frame.scale)
    glasses = find_glasses(image, points, masks[..., THINGS], frame)
    hair, hair_colour = find_hair(image, lab, masks[..., HAIR], frame)
    ears = find_ears(points, (masks[..., FACE_SKIN] > 0.4).astype(float), hair, frame)

    average = laid_onto(average_face(), points[:468])

    def drawn(ids, more=STRONGER):
        """These points as a caricature: pushed away from the average, but not in depth."""
        return points[ids] + (points[ids] - average[ids]) * more * np.array([1, 1, 0])

    eyes = [(drawn(up), drawn(low)) for up, low in zip(UPPER_LID, LOWER_LID)]
    brows = [(drawn(up, 0.14), drawn(low, 0.14)) for up, low in zip(BROW_TOP, BROW_FOOT)]
    face = {
        "version": FACE_VERSION,
        "jaw": tidy(drawn(OVAL, 0.14)),
        "eyes": [{"up": tidy(up), "low": tidy(low)} for up, low in eyes],
        "brows": [
            {"line": tidy((up + low) / 2), "thick": round(float((low - up)[:, 1].mean()), 1)}
            for up, low in brows
        ],
        "nose": {"base": tidy(points[NOSTRILS]), "bridge": tidy(points[BRIDGE])},
        "mouth": tidy(points[MOUTH]),
        "ears": ears,
        "hair": hair,
    }
    look = {
        "skin": skin_colour(image, lab, raw),
        "top": cloth_colours(image, masks[..., CLOTHES], frame),
    }
    look["hair"] = {"color": hair_colour} if hair else {}
    look["beard"] = {"style": beard, **({"color": beard_colour} if beard_colour else {})}
    look["glasses"] = {"shape": "none"}
    if glasses:
        look["glasses"] = {"shape": "own", "color": glasses["color"]}
        rims = []
        for side, rim, (up, low), ids in zip(
            (-1, 1), glasses["rims"], eyes, zip(UPPER_LID, LOWER_LID)
        ):
            moved = rim + np.r_[up, low][:, :2].mean(0) - points[ids[0] + ids[1], :2].mean(0)
            moved[:, 0] = side * np.maximum(side * moved[:, 0], 15)  # room for the bridge
            rims.append(tidy(moved))
        face["glasses"] = {"rims": rims, "thick": round(glasses["thick"], 1)}
    return face, look


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("photo", type=Path, help="one person, seen from the front")
    parser.add_argument(
        "--out", type=Path, default="doodle.json", help="the look; its face goes beside it"
    )
    args = parser.parse_args(argv)
    try:
        before = json.loads(args.out.read_text()) if args.out.exists() else {}
        face, look = fit(args.photo)
    except (FitError, OSError, ValueError) as exc:
        print(f"doodle: error: {exc}", file=sys.stderr)
        return 1
    args.out.with_name(FACE_FILE).write_text(json.dumps(face, separators=(",", ":")) + "\n")
    if "top" in before:  # the photo has no word for the kind of clothes, so it was set by hand
        look["top"] = {**look["top"], **before["top"]}
    args.out.write_text(json.dumps({**look, "face": FACE_FILE}, indent=2) + "\n")
    print(f"look\t{args.out}")
    print(f"beard\t{look['beard']['style']}\nglasses\t{look['glasses']['shape']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
