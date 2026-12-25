"""What makes a face that person's: exaggerated in the photo, and put back into the drawing.

portrait.py uses this around the image model, which keeps a face roughly and rounds off what is
unusual about it. A caricaturist does the opposite: they see how a face differs from the average one
and draw more of that. The jaw is measured on its own, because half of a face's shape is its line
from ear to ear, and the face model smooths its corners away.
"""

from typing import NamedTuple

import cv2
import numpy as np
from scipy.interpolate import RBFInterpolator

from face_fit import (
    FACE_SKIN,
    HAIR,
    LEFT_BROW,
    LEFT_EYE,
    LIPS,
    OVAL,
    RIGHT_BROW,
    RIGHT_EYE,
    SIZE,
    guessed,
    spots_under,
)

MORE_JAW = 0.35  # how much further from the average the jaw goes; a drawn line shows it strongly
MORE_FEATURES = 0.8  # and eyes, brows, nose and mouth
LARGER_EYES = 0.12  # friendlier, and still theirs
NOSE = [1, 2, 4, 98, 327, 168, 6]
PARTS = (RIGHT_EYE, LEFT_EYE, RIGHT_BROW, LEFT_BROW, LIPS, NOSE)
FOREHEAD, CHIN, NOSE_TIP, MOUTH, EARS = 10, 152, 1, (13, 14), (234, 454)
POINTS = 468  # without the irises
ANGLES = np.radians(np.arange(180, 361, 4))  # from ear to ear below the nose
WAYS = np.stack([np.cos(ANGLES), -np.sin(ANGLES)], 1)
CORRECTIONS = 2
FUNNY_EYES, FUNNY_MOUTH, FUNNY_EARS, FUNNY_NOSE = 0.4, 0.38, 0.4, -0.25  # how much larger
FUNNY_LOOSE = 0.75  # how much less a funny drawing is corrected: a real jaw on it is a block
CORNER, FLAT_CHIN = (0.925, 0.38), 0.3  # in half widths, and from the mouth down to the chin
SHORTER = 0.065  # of the face: a flat chin looks longer than a round one that ends as low
JUMP = 0.3  # what a step to a nearer or further place costs the line of a jaw, in darkness


class Likeness(NamedTuple):
    points: np.ndarray  # MediaPipe's, in the exaggerated photo
    jaw: np.ndarray  # one place for each of ANGLES
    bare: np.ndarray  # whether the jaw shows there, not hair or a beard


def face_height(points):
    return np.linalg.norm(points[FOREHEAD] - points[CHIN])


def patch_of(drawing, at):
    x, y = at.astype(int)
    return drawing[y - 5 : y + 5, x - 5 : x + 5].reshape(-1, 3)


def skin_of(drawing, points):
    """From forehead, nose and chin, the places that hair and blush mostly leave free."""
    return np.median(np.vstack([patch_of(drawing, points[i]) for i in (151, 9, 197, 199)]), 0)


def _middle(points):
    return 0.6 * points[list(MOUTH)].mean(0) + 0.4 * points[NOSE_TIP]


def _along(line):
    """Without the steps of single pixels, which a bend would show as a trembling hand."""
    return cv2.GaussianBlur(line.astype(np.float32), (1, 9), 1.5, borderType=cv2.BORDER_REPLICATE)


def _edge(shape, middle):
    """Where rays from the middle leave a shape for good; an open mouth is no edge."""
    far = np.arange(0, SIZE, 0.5)
    edge = []
    for way in WAYS:
        places = middle + np.outer(far, way)
        places = places[((places >= 0) & (places <= SIZE - 1)).all(1)]
        column, row = places.astype(int).T
        hits = np.flatnonzero(shape[row, column])
        edge.append(places[hits[-1] if len(hits) else 0])
    return np.array(edge)


def _filled(outline):
    shape = np.zeros((SIZE, SIZE), np.uint8)
    return cv2.fillPoly(shape, [np.round(outline).astype(np.int32)], 1)


def _fitted_to(line, other):
    """The other line in this one's width and height, so only the shape is left to differ."""
    return (other - other.min(0)) * np.ptp(line, 0) / np.ptp(other, 0) + line.min(0)


def _jaw(photo, points, average, detector):
    """The photo's jaw, how far it is outside an average one, and where it shows at all."""
    mask, middle = detector.mask(photo), _middle(points)
    skin = cv2.GaussianBlur((mask.argmax(-1) == FACE_SKIN).astype(np.float32), (0, 0), 2) > 0.5
    jaw = _edge(skin, middle)
    column, row = np.clip(jaw + 0.03 * face_height(points) * WAYS, 0, SIZE - 1).astype(int).T
    bare = mask[row, column].argmax(-1) != HAIR
    outside = ((jaw - _fitted_to(jaw, _edge(_filled(average), middle))) * WAYS).sum(1)
    # Both sides together: what differs between them is mostly how the head was held.
    sides, seen = np.stack([outside, outside[::-1]]), np.stack([bare, bare[::-1]])
    outside = (sides * seen).sum(0) / np.maximum(seen.sum(0), 1)
    return jaw, _along(outside[:, None]), bare


def _bent(picture, places, moves):
    """The picture with each place moved, and all between them moved along smoothly."""
    ends = np.linspace(0, SIZE, 5)
    rim = [(x, y) for x in ends for y in ends if x in (0, SIZE) or y in (0, SIZE)]
    grid = np.linspace(0, SIZE - 1, 80)
    back = RBFInterpolator(
        np.vstack([places + moves, rim]), np.vstack([-moves, np.zeros((len(rim), 2))]), smoothing=25
    )(np.stack(np.meshgrid(grid, grid), -1).reshape(-1, 2)).reshape(80, 80, 2)
    back = cv2.resize(back.astype(np.float32), (SIZE, SIZE), interpolation=cv2.INTER_CUBIC)
    down, across = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)
    return cv2.remap(picture, across + back[..., 0], down + back[..., 1], cv2.INTER_CUBIC,
                     borderMode=cv2.BORDER_REPLICATE)  # fmt: skip


def exaggerated(photo, detector):
    """The photo with more of what is unusual about the face, and where all of it is now."""
    points, scores = detector.look(photo)
    model, _ = guessed(points, scores)
    corners, shares, _ = spots_under(model, model.places(), points)

    def seen():
        return (model.project(model.places())[corners] * shares[..., None]).sum(1)[:POINTS]

    own = seen()
    model.shape[:] = 0
    usual = seen()
    average = model.project(model.places())[model.landmarks[:17]]
    places, size = points[:POINTS], face_height(points)
    # Its own length and width stay: a lean face made shorter is a child's.
    straight = [np.polyval(np.polyfit(usual[:, k], own[:, k], 1), usual[:, k]) for k in (0, 1)]
    moves = MORE_FEATURES * (own - np.stack(straight, 1))
    for eye in (RIGHT_EYE, LEFT_EYE):
        off = places - places[eye].mean(0)
        moves += LARGER_EYES * off * np.exp(-((off / (0.17 * size)) ** 2).sum(-1))[:, None]

    jaw, outside, bare = _jaw(photo, points, average, detector)
    wanted = jaw + MORE_JAW * outside * WAYS
    above = wanted[[0, -1]] - [0, 0.05 * size]
    hull = cv2.convexHull(np.vstack([wanted, above]).astype(np.float32))[:, 0]
    wanted = _along(_edge(_filled(hull), _middle(points)))  # a jaw has corners, but no dents

    outline = jaw.astype(np.float32)
    inner = [
        y < jaw[0][1] or cv2.pointPolygonTest(outline, (float(x), float(y)), True) > 0.09 * size
        for x, y in places
    ]
    bent = _bent(photo, np.vstack([places[inner], jaw]), np.vstack([moves[inner], wanted - jaw]))
    return bent, Likeness(detector.look(bent)[0], wanted, bare)


def funnier(photo, likeness, amount, detector):
    """Funny has to be in the picture: asked for in words, the model hardly changes a face."""
    points, size = likeness.points, face_height(likeness.points)
    grid = np.linspace(0, SIZE, 25)[1:-1]
    places = np.vstack([np.stack(np.meshgrid(grid, grid), -1).reshape(-1, 2), likeness.jaw])
    moves = np.zeros_like(places)
    for at, larger, reach in (
        (points[RIGHT_EYE].mean(0), FUNNY_EYES, (0.17, 0.17)),
        (points[LEFT_EYE].mean(0), FUNNY_EYES, (0.17, 0.17)),
        (points[list(MOUTH)].mean(0), FUNNY_MOUTH, (0.27, 0.16)),
        (points[NOSE_TIP], FUNNY_NOSE, (0.14, 0.18)),
        (points[EARS[0]], FUNNY_EARS, (0.16, 0.24)),
        (points[EARS[1]], FUNNY_EARS, (0.16, 0.24)),
    ):
        off = places - at
        near = np.exp(-((off / (np.array(reach) * size)) ** 2).sum(-1))
        moves += amount * larger * off * near[:, None]
    bent = _bent(photo, places, moves)
    jaw = likeness.jaw + moves[-len(likeness.jaw) :]
    return bent, Likeness(detector.look(bent)[0], jaw, likeness.bare)


def _drawn_jaw(drawing, points, skin):
    """The line a drawing has for a jaw: the darkest one without a jump, near where it is expected.

    A cheek's shadow is dark too but ends somewhere. None is found when a beard hides the jaw."""
    grey = cv2.GaussianBlur(drawing, (0, 0), 1).astype(float).mean(-1)
    guess, reach = points[OVAL].astype(np.float32), 0.08 * face_height(points)
    far = np.arange(20, 0.45 * SIZE)
    places = np.clip(_middle(points) + far[:, None] * WAYS[:, None], 0, SIZE - 1)
    column, row = np.moveaxis(places.round().astype(int), -1, 0)
    off = np.array(
        [[cv2.pointPolygonTest(guess, (float(x), float(y)), True) for x, y in r] for r in places]
    )
    dark = skin.mean() - grey[row, column]
    dark[np.abs(off) > reach] = -1e6
    darkest = dark.max(1)
    # Past the line may be a black collar, so what is dark enough counts the less the further out.
    worth = np.minimum(dark, 0.7 * np.median(darkest)) - far
    jump = JUMP * (far[:, None] - far) ** 2
    total, came = worth[0], []
    for own in worth[1:]:
        ways = total - jump
        came.append(ways.argmax(1))
        total = own + ways.max(1)
    path = [total.argmax()]
    for step in reversed(came):
        path.append(step[path[-1]])
    line = places[np.arange(len(WAYS)), path[::-1]]
    skinny = [
        np.abs(np.median(drawing[r[i], c[i]], 0) - skin).max() < 60
        for r, c, i in zip(row, column, (off > 0) & (off < 2 * reach))
    ]
    return line, (darkest > 35) & (np.mean(skinny) > 0.7)


def _evenly(line, count=None):
    """As many places at equal steps, so that two lines are compared corner by corner."""
    steps = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    at = np.linspace(0, steps[-1], count or len(line))
    return np.stack([np.interp(at, steps, line[:, k]) for k in (0, 1)], 1)


def corrected(drawing, likeness, detector, funny=0):
    """The drawing with its jaw and features where they belong; the model only comes close."""
    share = 1 - (FUNNY_LOOSE * funny) ** (1 / CORRECTIONS)
    side = drawing.shape[0]
    drawing = cv2.resize(drawing, (SIZE, SIZE), interpolation=cv2.INTER_CUBIC)
    wanted = np.array([likeness.points[part].mean(0) for part in PARTS])
    for _ in range(CORRECTIONS):
        points, _ = detector.look(drawing)
        drawn = np.array([points[part].mean(0) for part in PARTS])
        middle = wanted.mean(0)
        scale = np.linalg.norm(drawn - drawn.mean(0)) / np.linalg.norm(wanted - middle)

        def placed(places, middle=middle, scale=scale, drawn=drawn):
            return (places - middle) * scale + drawn.mean(0)

        jaw, found = _drawn_jaw(drawing, points, skin_of(drawing, points))
        right = found & likeness.bare
        moves = _evenly(_along(placed(likeness.jaw))) - _evenly(_along(jaw))
        places = [_evenly(_along(jaw))[right], *(points[part] for part in PARTS)]
        shifts = [np.repeat(move[None], len(part), 0)
                  for move, part in zip(placed(wanted) - drawn, PARTS)]  # fmt: skip
        drawing = _bent(drawing, np.vstack(places), share * np.vstack([moves[right], *shifts]))
    return cv2.resize(drawing, (side, side), interpolation=cv2.INTER_AREA)


def angular(drawing, likeness, amount, detector):
    """A wider jaw is only a larger one; it looks angular when its sides and chin are straight."""
    side = drawing.shape[0]
    drawing = cv2.resize(drawing, (SIZE, SIZE), interpolation=cv2.INTER_CUBIC)
    points, _ = detector.look(drawing)
    jaw, found = _drawn_jaw(drawing, points, skin_of(drawing, points))
    right, jaw = found & likeness.bare, _evenly(_along(jaw))
    (middle, ear), half = jaw[[0, -1]].mean(0), (jaw[-1][0] - jaw[0][0]) / 2
    mouth = points[list(MOUTH)].mean(0)[1]
    chin = jaw[:, 1].max() - SHORTER * face_height(points)
    sides = [(1, ear), (CORNER[0], mouth + CORNER[1] * (chin - mouth)), (FLAT_CHIN, chin)]
    corners = [(middle - half * x, y) for x, y in sides]
    corners += [(middle + half * x, y) for x, y in reversed(sides)]
    straight = _evenly(np.array(corners), len(jaw))
    keep = np.vstack([points[part] for part in PARTS] + [points[[*EARS, FOREHEAD]]])
    moves = amount * (_evenly(_along(straight)) - jaw)[right]
    drawing = _bent(drawing, np.vstack([jaw[right], keep]), np.vstack([moves, np.zeros_like(keep)]))
    return cv2.resize(drawing, (side, side), interpolation=cv2.INTER_AREA)
