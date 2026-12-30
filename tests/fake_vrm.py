"""A file that passes for a ready-made character, without downloading one."""

import json
import struct


def glb(**model):
    text = json.dumps({"asset": {"version": "2.0"}, **model}).encode()
    text += b" " * (-len(text) % 4)
    kind = int.from_bytes(b"JSON", "little")
    return struct.pack("<4s4I", b"glTF", 2, 20 + len(text), len(text), kind) + text


def ready_made_file(folder):
    path = folder / "character.vrm"
    path.write_bytes(glb(extensionsUsed=["VRM"]))
    return path
