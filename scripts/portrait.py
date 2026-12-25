# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "huggingface-hub",
#   "mediapipe==1.5.0",
#   "mflux==0.25.0; sys_platform == 'darwin' and platform_machine == 'arm64'",
#   "numpy==2.5.5",
#   "openvino-genai==2026.5.1; sys_platform != 'darwin' or platform_machine != 'arm64'",
#   "scipy==1.18.1",
# ]
# ///
"""Draw a person as an anime character that looks like them, and make the drawing talk.

Usage:
    uv run --script scripts/portrait.py draw PHOTO [MORE...] [--traits TEXT] [--wears TEXT]
        [--versions N] [--seed N] [--out FOLDER]
    uv run --script scripts/portrait.py animate DRAWING [--seed N] [--out LOOK.json]

character.py runs this; it is a separate script so that character.py stays stdlib only. The drawing
is done by FLUX.2 [klein] 4B (Apache-2.0), an image model that is downloaded once (4 to 5 GB, into
the Hugging Face cache) and runs on this computer: with mflux on Apple silicon, else with OpenVINO,
which needs about 11 GB of memory. A photo is read here and goes nowhere.

How it works: the face model says what is unusual about the face. The photo is bent to have more
of that, and childlike proportions, because the image model keeps the proportions it is given and
only changes the style. ``animate`` lets it redraw the chosen drawing with shut eyes and three
mouths, and keeps of those only the eyes and the mouths. It also lets it paint neck and clothes
green: that is where the head is cut off, whatever the hair or the beard.
"""

import argparse
import base64
import json
import os
import platform
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from scipy.interpolate import RBFInterpolator

from character import HEAD_FILE, HEAD_VERSION, merged
from face_fit import (
    SIZE,
    START,
    Detector,
    FitError,
    bend,
    cut,
    guessed,
    jaw_in,
    jaw_of,
    read_photo,
    spots_under,
)

DRAWN_PX = 512
PAPER = 245
STEPS = 4  # what the model was distilled for
MODELS = {  # by whether this is Apple silicon
    True: ("mflux-community/flux2-klein-4b-mflux-q4", "794cd159538149ad9830848508c31f0ea7088e58"),
    False: ("OpenVINO/FLUX.2-klein-4B-int4-ov", "bbe14e71af1b35e23613fc50cefe669ba90bdb81"),
}
PORTRAIT = (
    "Redraw this person as a cute, friendly Korean webtoon character with a big head on small "
    "shoulders. Keep their likeness: {traits}. Small simple nose. Open smile with teeth, {wears}. "
    "Delicate thin brown lines, soft pastel shading, soft blush, plain light background."
)
SAME = (
    "Keep everything else exactly the same: same face, same hair, same position, same lines and "
    "colours."
)
CUT = "Paint the neck and all the clothes in one flat bright green, without lines or shading. "
CHANGES = {
    "shut": "Close the eyes: two gently curved closed eyelids with lashes, happily blinking. ",
    "rest": "Close the mouth: lips together in a gentle smile, no teeth showing. ",
    "ah": "Open the mouth as if talking and saying 'ah': upper teeth, dark inside, tongue kept in. ",
    "oh": "Open the mouth in a small round 'o' as if talking: an open dark oval between thin lips, "
    "cheerful. ",
}
MORE_UNUSUAL = 1.0  # how much further from the average face a caricature goes than the person
TRIES = 3  # seeds for a change the model didn't make, or made to the whole face
EYES = ((33, 133), (362, 263))  # MediaPipe's corners of each eye
CORNERS, UPPER_LIP, LIPS_BELOW, NOSE, UNDER_NOSE, FOREHEAD, CHIN = (61, 291), 13, 17, 4, 2, 10, 152
TEMPLES = (127, 356)


class Painter:
    """The image model, loaded once because that takes longer than many a picture."""

    def __init__(self):
        from huggingface_hub import snapshot_download

        self.apple = sys.platform == "darwin" and platform.machine() == "arm64"
        name, revision = MODELS[self.apple]
        folder = snapshot_download(name, revision=revision)
        if self.apple:
            from mflux.models.flux2.variants import Flux2KleinEdit

            self.model = Flux2KleinEdit(model_path=folder)
        else:
            # Loading it reports to Google Analytics otherwise, and the user was told nothing goes out.
            os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"
            import openvino
            import openvino_genai

            self.tensor = openvino.Tensor
            self.model = openvino_genai.Image2ImagePipeline(folder, "CPU")

    def paint(self, prompt, picture, seed):
        picture = cv2.resize(picture, (DRAWN_PX, DRAWN_PX), interpolation=cv2.INTER_AREA)
        size = {"num_inference_steps": STEPS, "width": DRAWN_PX, "height": DRAWN_PX}
        if not self.apple:
            return self.model.generate(
                prompt, self.tensor(picture[None].copy()), rng_seed=seed, **size
            ).data[0]
        with tempfile.TemporaryDirectory(prefix="portrait-") as folder:
            source = Path(folder) / "in.png"
            write(source, picture)
            painted = self.model.generate_image(seed, prompt, image_paths=[source], **size)
        return np.array(painted.image.convert("RGB"))


def write(path, picture):
    cv2.imwrite(str(path), cv2.cvtColor(picture, cv2.COLOR_RGB2BGR))


def eased(value, low, high):
    share = np.clip((value - low) / (high - low), 0, 1)
    return share * share * (3 - 2 * share)


def on_paper(photo, detector):
    """The person without the room behind them, which the model would draw too."""
    person = eased(1 - detector.mask(photo)[..., 0], 0.3, 0.7).astype(np.float32)
    person = cv2.GaussianBlur(person, (0, 0), 1.2)[..., None]
    return (photo * person + PAPER * (1 - person)).astype(np.uint8)


def caricature(photo, detector):
    """The photo bent as a caricaturist would see it, for the model to keep."""
    points, scores = detector.look(photo)
    model, expected = guessed(points, scores)
    jaw = jaw_in(detector.mask(photo), points)  # the points only guess it, and it is half the face
    for _ in range(3):
        rim, usable = jaw_of(model, model.places(), jaw)
        spots = [model.landmarks[17:, None], rim[:, None]]
        bend(
            model,
            np.vstack([np.repeat(s, 3, 1) for s in spots]),
            np.tile([1.0, 0, 0], (sum(map(len, spots)), 1)),
            np.vstack([points[START[17:]], jaw]),
            np.r_[np.ones(len(spots[0])), usable * 2.0],
            expected,
        )
    corners, shares, _ = spots_under(model, model.places(), points)

    def seen():
        return (model.project(model.places())[corners] * shares[..., None]).sum(1)[:468]

    own, usual = seen(), model.own.copy()
    model.own[6 : 6 + model.kinds] *= 1 + MORE_UNUSUAL
    push = seen() - own
    model.own = usual
    places = points[:468]
    tall = np.linalg.norm(places[FOREHEAD] - places[CHIN])

    def around(at, reach):
        return np.exp(-(((places - at) / (reach * tall)) ** 2).sum(-1))[:, None]

    push -= push.mean(0)
    for pair in EYES:  # childlike: larger and lower eyes, a small nose, a higher mouth
        eye = places[list(pair)].mean(0)
        push += 0.22 * (places - eye) * around(eye, 0.17) + [0, 0.02 * tall] * around(eye, 0.2)
    nose, mouth = places[NOSE], places[[13, 14]].mean(0)
    push -= 0.25 * (places - nose) * around(nose, 0.16) + [0, 0.025 * tall] * around(mouth, 0.2)

    ends = np.linspace(0, SIZE, 5)
    rim = [(x, y) for x in ends for y in ends if x in (0, SIZE) or y in (0, SIZE)]
    grid = np.linspace(0, SIZE - 1, 80)
    back = RBFInterpolator(
        np.vstack([places + push, rim]), np.vstack([-push, np.zeros((len(rim), 2))]), smoothing=50
    )(np.stack(np.meshgrid(grid, grid), -1).reshape(-1, 2)).reshape(80, 80, 2)
    back = cv2.resize(back.astype(np.float32), (SIZE, SIZE), interpolation=cv2.INTER_CUBIC)
    down, across = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)
    bent = cv2.remap(photo, across + back[..., 0], down + back[..., 1], cv2.INTER_CUBIC,
                     borderValue=(PAPER,) * 3)  # fmt: skip

    # A big head on small shoulders, with paper above the hair.
    x, y = (places + push)[CHIN]
    crown = np.where((np.abs(bent.astype(int) - PAPER).max(-1) > 40).any(1))[0].min()
    line = 0.83 * SIZE
    larger = min(1.22, (line - 0.07 * SIZE) / (y - crown))
    below = eased(down, line, line + 0.15 * SIZE)
    scale = (1 - below) / larger + below * 1.35
    return cv2.remap(
        bent,
        (x + (across - SIZE / 2) * scale).astype(np.float32),
        (y + (down - line) * scale).astype(np.float32),
        cv2.INTER_CUBIC,
        borderValue=(PAPER,) * 3,
    )


def draw(args):
    """Several drawings, because a person sees at once which one is them and no measure does."""
    detector = Detector()
    seen = [
        caricature(on_paper(cut(read_photo(p), detector), detector), detector) for p in args.photo
    ]
    prompt = PORTRAIT.format(traits=args.traits.strip(" ."), wears=args.wears.strip(" ."))
    args.out.mkdir(parents=True, exist_ok=True)
    painter, drawings = Painter(), []
    for n in range(args.versions):
        drawing = painter.paint(prompt, seen[n % len(seen)], args.seed + n)
        path = args.out / f"portrait-{n + 1}.png"
        write(path, drawing)
        drawings.append(cv2.putText(drawing.copy(), str(n + 1), (14, 44), 0, 1.4, (90, 90, 90), 3))
        print(f"portrait\t{path}", flush=True)
    photos = [cv2.resize(cut(read_photo(p), detector), (DRAWN_PX, DRAWN_PX)) for p in args.photo]
    write(args.out / "choices.png", np.hstack([photos[0], *drawings]))
    print(f"choices\t{args.out / 'choices.png'}")


def changed(one, other):
    return np.abs(one.astype(int) - other).max(-1) > 40


def redrawn(painter, drawing, change, area, seed):
    """The drawing with one thing changed. The model sometimes changes nothing, or too much."""
    best = (np.inf, None)
    for n in range(TRIES):
        picture = painter.paint(CHANGES[change] + SAME, drawing[-DRAWN_PX:], seed + n)
        picture = np.vstack([drawing[:-DRAWN_PX], picture])
        moved = changed(picture, drawing)
        stray = moved[~area].mean()
        if moved[area].mean() > 0.015 and stray < best[0]:
            best = (stray, picture)
        if best[0] < 0.02:
            break
    if best[1] is None and change == "rest":
        best = (0, drawing)  # it smiles with its mouth shut already
    if best[1] is None:
        raise FitError(f"the model would not draw {change!r}; try another --seed or drawing")
    print(f"{change}\t{best[0]:.1%} of the rest changed", flush=True)
    return best[1]


def face_in(drawing, points):
    oval = cv2.convexHull(points[:, :2].astype(np.int32))
    return cv2.fillConvexPoly(np.zeros(drawing.shape[:2], np.uint8), oval, 1)


def person_in(drawing, points):
    """Everything but the paper, also where it shows between locks of hair; eyes and teeth stay."""
    paper = np.median(
        np.vstack([drawing[: DRAWN_PX // 2, :6], drawing[: DRAWN_PX // 2, -6:]]), (0, 1)
    )
    alike = (np.abs(drawing - paper).max(-1) < 14).astype(np.uint8)
    _, parts, sizes, _ = cv2.connectedComponentsWithStats(alike, connectivity=4)
    half = len(drawing) // 2
    face = face_in(drawing, points) > 0
    off = np.bincount(parts.ravel(), np.abs(drawing - paper).max(-1).ravel()) / sizes[:, -1]
    # Pale ears and white hair look like paper too, but no ear is above the eyes and hair is larger.
    above = sizes[:, cv2.CC_STAT_TOP] + sizes[:, cv2.CC_STAT_HEIGHT] < points[EYES[0][0]][1]
    islands = np.flatnonzero((sizes[:, -1] > 40) & (sizes[:, -1] < 400) & (above | (off < 5)))
    between = np.setdiff1d(islands, parts[face])
    gone = np.unique(np.r_[parts[0], parts[:half, 0], parts[:half, -1], between])
    return ~np.isin(parts, gone[gone > 0])


def green(picture):
    red, leaf, blue = np.moveaxis(picture.astype(int), -1, 0)
    return leaf - np.maximum(red, blue) > 40


def crop(picture, box, size):
    x, y, width, height = box
    move = np.array(
        [[size[0] / width, 0, -x * size[0] / width], [0, size[1] / height, -y * size[1] / height]]
    )
    return cv2.warpAffine(
        picture, move, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )


def uri(picture):
    kind = cv2.COLOR_RGBA2BGRA if picture.shape[2] == 4 else cv2.COLOR_RGB2BGR
    _, data = cv2.imencode(".webp", cv2.cvtColor(picture, kind), [cv2.IMWRITE_WEBP_QUALITY, 88])
    return "data:image/webp;base64," + base64.b64encode(data).decode()


def cloth_of(seen):
    """The clothes' colour: the commonest one where neck and clothes are, unless that is skin."""
    kinds, counts = np.unique(seen // 32, axis=0, return_counts=True)
    return np.median(seen[(seen // 32 == kinds[counts.argmax()]).all(1)], 0)


def framed(drawing):
    """The drawing as the model wants it, with paper above the hair, which may touch the edge."""
    height, width = drawing.shape[:2]
    side = max(height, width)
    left = (side - width) // 2
    drawing = cv2.copyMakeBorder(
        drawing, side - height, 0, left, side - width - left, cv2.BORDER_REPLICATE
    )
    drawing = cv2.resize(drawing, (DRAWN_PX, DRAWN_PX), interpolation=cv2.INTER_AREA)
    drawing = cv2.copyMakeBorder(drawing, 24, 0, 0, 0, cv2.BORDER_REPLICATE)
    drawing[:24] = np.median(drawing[24:60, [0, -1]], (0, 1))
    return drawing


def throat_in(drawing, points):
    """The model forgets to paint some necks: bare skin past the line of the jaw or of a beard."""
    bare = np.abs(drawing - skin_of(drawing, points)).max(-1) < 40
    bare[: int(points[LIPS_BELOW][1])] = False
    face = face_in(drawing, points)
    _, parts, sizes, _ = cv2.connectedComponentsWithStats((bare & (face == 0)).astype(np.uint8))
    far = (parts > 0) & (cv2.dilate(face, np.ones((25, 25), np.uint8)) == 0)
    solid = cv2.morphologyEx(far.astype(np.uint8), cv2.MORPH_OPEN, np.ones((4, 4))) > 0
    beyond = np.bincount(parts[solid], minlength=len(sizes)) > 0.3 * sizes[:, cv2.CC_STAT_AREA]
    beyond[0] = False
    return beyond[parts]


def head_and_body(painter, drawing, points, seed):
    """Two masks and where the head ends under the chin: at the neck, or at the end of a beard."""
    person, (x, y), top = person_in(drawing, points), points[CHIN].astype(int), points[FOREHEAD][1]
    beside = (y - int(top)) // 12
    throat = person & throat_in(drawing, points)
    for n in range(TRIES):
        painted = painter.paint(CUT + SAME, drawing[-DRAWN_PX:], seed + n)
        body = throat | (person & green(np.vstack([drawing[:-DRAWN_PX], painted])))
        head = without_scraps(person, body)
        end = y - 5 + int(np.argmin(head[y - 5 :, x]))
        neck = np.s_[end:, x - beside : x + beside]
        # Its colours may be off, as long as all below the chin is green and nothing of the face.
        if y - 5 < end < y + 0.6 * (y - top) and body[neck].sum() > 0.8 * person[neck].sum():
            return head, body, end
    raise FitError("the head can't be told from the body; try another --seed or drawing")


def without_scraps(person, body):
    """The head alone: the collar's and shoulders' lines hang on at the cut, thinner than hair."""
    body = cv2.dilate(body.astype(np.uint8), np.ones((3, 3), np.uint8))
    head = (person & (body == 0)).astype(np.uint8)
    solid = cv2.morphologyEx(head, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    head = np.where(cv2.dilate(body, np.ones((25, 25), np.uint8)), solid, head)
    _, parts, sizes, _ = cv2.connectedComponentsWithStats(head)
    return (parts == 1 + sizes[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)


def with_ends(head, drawing, high):
    """The hair that leaves the picture below ends in rounded locks, not in a straight cut."""
    head, drawing = head.copy(), drawing.copy()
    height, width = head.shape
    line = np.percentile(drawing[head > 0], 2, axis=0)
    ends = np.flatnonzero(np.diff(np.r_[0, head[-1], 0]))
    for left, right in ends.reshape(-1, 2):
        across = (np.arange(left, right) + 0.5 - (left + right) / 2) / ((right - left) / 2)
        lowest = height - 1 - min(high, right - left) * (1 - np.sqrt(1 - across**2))
        over = np.mgrid[0:height, left:right][0] - lowest
        head[:, left:right][over > 0] = 0
        drawing[:, left:right][(over > -4) & (over <= 0)] = line
    return head, drawing


def animated(drawing, painter, detector, seed):
    """What assets/head-anime.js draws, and the look's colours that go with it."""
    drawing = framed(drawing)
    shape = drawing.shape[:2]
    points = detector.look(drawing)[0]
    tall = np.linalg.norm(points[FOREHEAD] - points[CHIN])
    down, across = np.mgrid[0 : shape[0], 0 : shape[1]]
    below = down > points[UNDER_NOSE][1]
    head, body, chin = head_and_body(painter, drawing, points, seed)

    rows, columns = np.where(head)
    corner = np.array([max(columns.min() - 4, 0), max(rows.min() - 4, 0)])
    size = np.minimum([columns.max() + 5, rows.max() + 5], shape[::-1]) - corner

    eyes = [(points[[a, b]].mean(0), abs(points[a][0] - points[b][0]) / 2) for a, b in EYES]
    lids = [(x - 1.6 * r, y - 1.1 * r, 3.2 * r, 2.2 * r) for (x, y), r in eyes]
    area = {"shut": np.zeros(shape, bool)}
    for left, top, width, height in lids:
        area["shut"] |= (abs(across - left - width / 2) < width / 2) & (
            abs(down - top - height / 2) < height / 2
        )
    area |= dict.fromkeys(("rest", "ah", "oh"), below & (head > 0))
    drawings = {name: redrawn(painter, drawing, name, area[name], seed) for name in area}

    # One box holds every mouth and the smile's creases, clear of the line round the head.
    mouths = [drawings[name] for name in ("rest", "ah", "oh")]
    marks = [detector.look(m)[0] for m in mouths]
    middle = points[list(CORNERS)].mean(0)[0]
    half = 1.5 * max(abs(m[list(CORNERS), 0] - middle).max() for m in (points, *marks))
    upper = points[UNDER_NOSE][1]
    lower = min(max(m[LIPS_BELOW][1] for m in marks) + 0.07 * tall, chin - 0.03 * tall)
    box = np.array([middle - half, upper, 2 * half, lower - upper])
    deep = cv2.distanceTransform(head, cv2.DIST_L2, 5) / tall
    gap = np.minimum(half - abs(across - middle), 2 * np.minimum(down - upper, lower - down)) / tall
    shows = (255 * eased(deep, 0.03, 0.06) * eased(gap, 0, 0.06)).astype(np.uint8)
    skin = np.median(patch_of(drawing, points[199]), 0)
    keep = eased(deep, 0.018, 0.03)[..., None]
    mouth_px = (256, round(256 * box[3] / box[2]))

    def matched(picture, box, size):
        """The model shifts a colour a little each time; the patch's rim says by how much."""
        new, old = crop(picture, box, size).astype(float), crop(drawing, box, size)
        rim = np.ones(size[::-1], bool)
        rim[size[1] // 10 : -size[1] // 10, size[0] // 10 : -size[0] // 10] = False
        return np.clip(new - np.median((new - old)[rim], 0), 0, 255).astype(np.uint8)

    strip = [
        np.dstack([matched((m * keep + skin * (1 - keep)).astype(np.uint8), box, mouth_px),
                   crop(shows, box, mouth_px)])
        for m in mouths
    ]  # fmt: skip

    def share(xy):
        return ((np.asarray(xy, float) - corner) / size).round(4).tolist()

    area_shown = np.s_[corner[1] : corner[1] + size[1], corner[0] : corner[0] + size[0]]
    shown, face = with_ends(head, drawing, 0.12 * tall)
    soft = cv2.GaussianBlur(
        cv2.erode(shown, np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), 0.7
    )
    look = {
        "skin": colour(skin_of(drawing, points)),
        "top": {"color": colour(cloth_of(drawing[body]))},
    }
    return {
        "width": int(size[0]),
        "height": int(size[1]),
        "face": uri(np.dstack([face, (soft * 255).astype(np.uint8)])[area_shown]),
        "lids": uri(np.hstack([matched(drawings["shut"], lid, (192, 132)) for lid in lids])),
        "mouths": uri(np.hstack(strip)),
        "eyes": [[*share(at), *(np.array([r, r / 2]) / size).round(4).tolist()] for at, r in eyes],
        "mouth": [*share(box[:2]), *(box[2:] / size).round(4).tolist()],
        "lip": round(float((marks[1][UPPER_LIP][1] - upper) / (lower - upper)), 3),
        "chin": share((points[CHIN][0], chin)),
        "nose": share(points[NOSE]),
        "sides": [share(points[k])[0] for k in TEMPLES],
    }, look


def patch_of(drawing, at):
    x, y = at.astype(int)
    return drawing[y - 5 : y + 5, x - 5 : x + 5].reshape(-1, 3)


def skin_of(drawing, points):
    """From forehead, nose and chin, the places that hair and blush mostly leave free."""
    return np.median(np.vstack([patch_of(drawing, points[i]) for i in (151, 9, 197, 199)]), 0)


def colour(rgb):
    return "#{:02x}{:02x}{:02x}".format(*(int(v) for v in rgb))


def animate(args):
    before = json.loads(args.out.read_text()) if args.out.exists() else {}
    drawing, detector = read_photo(args.drawing), Detector()
    drawn, look = animated(drawing, Painter(), detector, args.seed)
    head = {"version": HEAD_VERSION, "drawn": drawn}
    args.out.with_name(HEAD_FILE).write_text(json.dumps(head, separators=(",", ":")) + "\n")
    args.out.write_text(json.dumps(merged(before, look), indent=2) + "\n")
    print(f"look\t{args.out}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(required=True)
    drawing = commands.add_parser("draw", help="draw portraits of a person to choose from")
    drawing.add_argument("photo", type=Path, nargs="+", help="from the front, the best one first")
    drawing.add_argument(
        "--traits",
        default="the same face shape, eyes, brows and hair",
        help="what makes the face theirs, in a few words each",
    )
    drawing.add_argument("--wears", default="the same clothes", help="'black collared shirt'")
    drawing.add_argument("--versions", type=int, default=4, help="how many to draw; default: 4")
    drawing.add_argument("--seed", type=int, default=2, help="another number, other drawings")
    drawing.add_argument(
        "--out", type=Path, default=Path("portrait"), help="their folder; default: portrait"
    )
    drawing.set_defaults(run=draw)
    moving = commands.add_parser("animate", help="make the chosen portrait able to talk")
    moving.add_argument("drawing", type=Path)
    moving.add_argument(
        "--seed", type=int, default=2, help="another number if an eye or mouth is wrong"
    )
    moving.add_argument(
        "--out", type=Path, default=Path("look.json"), help="the look; head.json goes beside it"
    )
    moving.set_defaults(run=animate)
    args = parser.parse_args(argv)
    try:
        args.run(args)
    except (FitError, OSError, ValueError) as exc:
        print(f"portrait: error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
