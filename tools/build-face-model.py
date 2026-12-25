#!/usr/bin/env python3
"""Rebuilds the face model a fitted head is made from, out of ICT-FaceKit's OBJ files.

Usage:
    git clone --depth 1 https://github.com/USC-ICT/ICT-FaceKit
    uv run --with numpy python tools/build-face-model.py ICT-FaceKit/FaceXModel

Writes assets/head-mesh.json, which goes into every page with a fitted head (triangles, texture
places and what moves when it talks), and assets/face-model.npz, which only scripts/face_fit.py
reads (the average face, 60 ways people differ, and expressions). Run it only to change them.
"""

import base64
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SHAPES = 60
# The model's own eyes, tear film and eye shadows are left out: assets/head.js draws better ones.
PARTS = {
    "M_Face": "face",
    "M_BackHead": "back",
    "M_Teeth": "teeth",
    "M_GumsTongue": "gums",
    "M_EyeLashes": "lashes",
}
BOTH = ("_L", "_R")
MOVES = {
    "jawOpen": ["jawOpen"],
    "smile": ["mouthSmile"],
    "upper": ["mouthUpperUp"],
    "lower": ["mouthLowerDown"],
    "funnel": ["mouthFunnel"],
    "pucker": ["mouthPucker"],
    "blink": ["eyeBlink"],
    "squint": ["eyeSquint"],
    "cheeks": ["cheekSquint"],
    "browUp": ["browInnerUp", "browOuterUp"],
    "browDown": ["browDown"],
}
# What a photo's expression is described with, so a smile is not mistaken for the person's shape.
FITTED = ["jawOpen", "smile", "upper", "lower", "blink", "squint", "cheeks", "browUp", "browDown"]


def vertices(path):
    with open(path) as lines:
        return np.array([line.split()[1:4] for line in lines if line.startswith("v ")], float)


def triangles(path):
    """Corners as (place, texture place) pairs per part; the model has quads."""
    part, texture, corners = None, [], {name: [] for name in PARTS.values()}
    for line in open(path):
        kind, *rest = line.split() or [""]
        if kind == "vt":
            texture.append([float(v) for v in rest[:2]])
        elif kind == "usemtl":
            part = PARTS.get(rest[0])
        elif kind == "f" and part:
            face = [tuple(int(v) - 1 for v in corner.split("/")[:2]) for corner in rest]
            for i in range(1, len(face) - 1):
                corners[part] += [face[0], face[i], face[i + 1]]
    return np.array(texture), corners


def text(array):
    return base64.b64encode(np.ascontiguousarray(array).tobytes()).decode()


def small(array, kind):
    """Whole numbers and the factor that undoes them."""
    top = np.iinfo(kind).max
    factor = float(np.abs(array).max() / top)
    return (array / factor).round().astype(kind), factor


def main(source):
    source = Path(source)
    names = ["generic_neutral_mesh"] + [f"identity{i:03d}" for i in range(SHAPES)]
    pieces = {
        part: [part] if (source / f"{part}.obj").exists() else [part + side for side in BOTH]
        for parts in MOVES.values()
        for part in parts
    }
    names += [name for group in pieces.values() for name in group]
    with ProcessPoolExecutor() as pool:
        shapes = dict(zip(names, pool.map(vertices, [source / f"{n}.obj" for n in names])))
    mean = shapes["generic_neutral_mesh"]
    texture, corners = triangles(source / "generic_neutral_mesh.obj")

    used = sorted({place for part in corners.values() for place, _ in part})
    place_of = {old: new for new, old in enumerate(used)}
    first, twins, uv = {}, {}, np.zeros((len(used), 2))
    index = {}
    for part, pairs in corners.items():
        out = []
        for old, where in pairs:
            v = place_of[old]
            if first.setdefault(v, where) == where:
                uv[v] = texture[where]
                out.append(v)
            else:  # the picture has a seam here, so the place is needed twice
                out.append(twins.setdefault((v, where), len(used) + len(twins)))
        index[part] = np.array(out, "u2")
    uv = np.vstack([uv, [texture[where] for _, where in twins]])

    moves = {
        name: sum(shapes[n] - mean for part in parts for n in pieces[part])[used]
        for name, parts in MOVES.items()
    }
    sparse = {}
    for name, move in moves.items():
        at = np.where(np.abs(move).max(1) > 0.004)[0]
        by, factor = small(move[at], np.int8)
        sparse[name] = {"at": text(at.astype("u2")), "by": text(by), "k": factor}
    mesh = {
        "count": len(used),
        "twin": text(np.array([v for v, _ in twins], "u2")),
        "uv": text((uv / 8 * 65535).round().astype("u2")),
        "index": {part: text(places) for part, places in index.items()},
        "moves": sparse,
    }
    (ASSETS / "head-mesh.json").write_text(json.dumps(mesh, separators=(",", ":")) + "\n")

    differ = np.stack([shapes[f"identity{i:03d}"] - mean for i in range(SHAPES)])[:, used]
    factors = np.abs(differ).max((1, 2)) / 127
    # The eyeballs are only needed as a middle and a size, which move with the person's shape.
    eyes = {"left": range(21451, 22221), "right": range(23021, 23791)}
    balls = np.concatenate([list(places) for places in eyes.values()])
    np.savez_compressed(
        ASSETS / "face-model.npz",
        mean=mean[used].astype("f4"),
        shapes=(differ / factors[:, None, None]).round().astype("i1"),
        factors=factors,
        eyes=mean[balls].astype("f4"),
        eye_shapes=np.stack([shapes[f"identity{i:03d}"] - mean for i in range(SHAPES)])[
            :, balls
        ].astype("f2"),
        expressions=np.stack([moves[name] for name in FITTED]).astype("f2"),
        expression_names=FITTED,
        landmarks=[
            place_of[v]
            for v in json.loads((source / "vertex_indices.json").read_text())[
                "idx_to_landmark_verts"
            ]
        ],
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
