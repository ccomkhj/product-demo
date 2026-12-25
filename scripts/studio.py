"""The studio: a page in the user's browser to add camera clips to a finished demo, like Loom.

    uv run python scripts/studio.py demos/<slug> [--no-open]

Play the demo, press Record where something needs explaining, talk, press Stop. Every change goes
straight into ``demos/<slug>/post.json``, so nothing is lost when the page is closed. Finish renders
like postprocess.py. The script ends when the user presses Done or has closed the page, and prints
the lines of the last render, then ``studio  <finished|not rendered>  <n> camera clips``.
"""

import argparse
import json
import math
import shutil
import sys
import tempfile
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor, wait
from http.server import ThreadingHTTPServer
from pathlib import Path
from secrets import token_hex
from urllib.parse import parse_qs, urlsplit

import camera
import demo_paths
import postprocess
from avatar import CORNERS, DEFAULT_CORNER, camera_geometry
from demo_spec import read_json_object
from edit_map import EditMapError
from edit_map import read as read_edit_map
from local_page import CHUNK, PageHandler, new_token
from post_plan import CAMERA_SIZE, RecipeError, card_defaults, source_time, validate_recipe
from subtitles import srt_text

PORT = 47615  # always the same, so the browser remembers that it may use the camera
MAX_UPLOAD = 2 << 30
GONE_S, UNSEEN_S = 180, 1800  # a hidden tab still calls once a minute; opening one can take a while
PROBLEMS = (camera.CameraError, RecipeError, EditMapError, postprocess.PostError, OSError)


class Studio:
    """One demo being edited: the recipe on disk is the truth, everything here can be rebuilt."""

    def __init__(self, demo_dir):
        self.demo_dir = Path(demo_dir)
        self.recipe_path = demo_paths.recipe(demo_dir)
        self.lock = threading.RLock()
        self.source = postprocess.source_video(self.recipe(), self.demo_dir)
        if not self.source.is_file():
            raise postprocess.PostError(f"no finished video at {self.source}; make the demo first")
        self.seconds, *self.frame = postprocess.probe(self.source)
        self.edit_map = read_edit_map(self.source)
        spec_path = demo_paths.spec(demo_dir)
        self.spec = (
            read_json_object(spec_path, "demo spec", postprocess.PostError)
            if spec_path.is_file()
            else {}
        )
        self.photo = postprocess.bubble_of(self.spec)
        self.loudness = camera.loudness(self.source)
        self.pauses = camera.pauses(self.source, self.seconds)
        self.writer = ThreadPoolExecutor(max_workers=1)  # one speech model in memory at a time
        self.writing, self.notes, self.removed, self.pictures = {}, {}, {}, {}
        self.render = {"state": "idle"}
        self.lines = []

    # --- the recipe -------------------------------------------------------------------

    def recipe(self):
        if not self.recipe_path.is_file():
            return {}
        recipe = read_json_object(self.recipe_path, "post recipe", RecipeError)
        validate_recipe(recipe)
        return recipe

    def _save(self, recipe):
        validate_recipe(recipe)
        pending = self.recipe_path.with_suffix(".json.part")
        pending.write_text(
            json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        pending.replace(self.recipe_path)
        self._outdated()

    def _outdated(self):
        """The last render no longer shows the demo as it is now."""
        if self.render["state"] in ("done", "failed"):
            self.render, self.lines = {"state": "idle"}, []

    def _change_clips(self, change):
        """``change`` edits the list of camera entries in place."""
        with self.lock:
            recipe = self.recipe()
            clips = recipe.pop("camera", [])
            change(clips)
            self._save({**recipe, "camera": clips} if clips else recipe)

    def _index(self, clips, clip_id):
        for index, entry in enumerate(clips):
            if Path(entry["file"]).stem == clip_id:
                return index
        raise RecipeError("this clip is no longer in the demo")

    def clip_path(self, clip_id):
        clips = self.recipe().get("camera", [])
        return self.demo_dir / clips[self._index(clips, clip_id)]["file"]

    def _time(self, at_s):
        """A scene anchor where there is one, so the clip stays put when the demo is re-composed."""
        at_s = min(max(at_s, 0.0), self.seconds)
        scenes = self.edit_map.scenes if self.edit_map else ()
        scene = next((s for s in reversed(scenes) if s.start_s <= at_s), None)
        if scene is None:
            return _whole_ms(at_s)
        return {"scene": scene.id, "offset_s": _whole_ms(at_s - scene.start_s)}

    # --- camera clips -----------------------------------------------------------------

    def add(self, recording, at_s, corner, replaces=None):
        clip_id = token_hex(4)
        clip = demo_paths.camera_clip(self.demo_dir, clip_id)
        start, end = camera.import_recording(recording, clip, self.loudness)
        entry = {
            "file": str(clip.relative_to(self.demo_dir)),
            "at": self._time(at_s),
            "from": start,
            "to": end,
            "corner": corner,
        }

        def insert(clips):
            if replaces:
                clips[self._index(clips, replaces)] = entry
            else:
                clips.append(entry)

        self._change_clips(insert)
        self.writing[clip_id] = self.writer.submit(self._write_down, clip_id, clip, end)
        return clip_id

    def _write_down(self, clip_id, clip, end_s):
        srt = demo_paths.srt(clip)
        try:
            words = camera.transcribe(clip)
            if words and not srt.is_file():  # the user may have typed them already
                srt.write_text(srt_text(camera.cues_from_words(words, end_s)), encoding="utf-8")
        except Exception as exc:  # in a thread nobody waits for, so the page has to say it
            self.notes[clip_id] = str(exc)
            print(f"studio: warning: no subtitles for {clip.name}: {exc}", file=sys.stderr)

    def change(self, clip_id, wanted):
        def apply(clips):
            entry = clips[self._index(clips, clip_id)]
            if "corner" in wanted:
                entry["corner"] = wanted["corner"]
            if "at_s" in wanted:
                entry["at"] = self._time(float(wanted["at_s"]))

        self._change_clips(apply)
        if "text" in wanted:
            clip = self.clip_path(clip_id)
            entry = next(e for e in self.recipe()["camera"] if Path(e["file"]).stem == clip_id)
            srt, text = demo_paths.srt(clip), str(wanted["text"])
            span = entry.get("from", 0.0), entry.get("to", camera.probe(clip)[0])
            cues = camera.rewrite(postprocess.read_cues(srt), text, span) if text.strip() else []
            srt.write_text(srt_text(cues), encoding="utf-8")
            self._outdated()

    def remove(self, clip_id):
        """Out of the demo, but the recording stays on disk: it can't be made again."""

        def take(clips):
            index = self._index(clips, clip_id)
            self.removed[clip_id] = index, clips.pop(index)

        self._change_clips(take)

    def restore(self, clip_id):
        index, entry = self.removed.pop(clip_id)
        self._change_clips(lambda clips: clips.insert(index, entry))

    # --- the other quick edits ----------------------------------------------------------

    def edit(self, wanted):
        """The edits that need no words. What the recipe says beyond them stays."""
        with self.lock:
            recipe = self.recipe()
            if "speed" in wanted:
                recipe["speed"] = wanted["speed"]
                if wanted["speed"] == 1:
                    del recipe["speed"]
            for key in ("progress_bar", "click_sounds"):
                if key in wanted:
                    _switch(recipe, key, wanted[key])
            cards = recipe.pop("cards", {})
            for name, key in (("title", "title"), ("closing", "text")):
                if name in wanted:
                    _switch(cards, name, wanted[name] is not None)
                    if wanted[name] is not None:
                        cards[name].pop(key, None)
                        if text := str(wanted[name]).strip():
                            cards[name][key] = text
            self._save({**recipe, "cards": cards} if cards else recipe)

    # --- finish -------------------------------------------------------------------------

    def finish(self):
        with self.lock:
            if self.render["state"] in ("writing", "running"):
                return
            self.render = {"state": "writing", "done": 0, "total": 1}
        threading.Thread(target=self._finish).start()

    def _finish(self):
        wait(list(self.writing.values()))
        warnings = []

        def progress(done, total):
            self.render = {"state": "running", "done": done, "total": total}

        try:
            if not self.recipe_path.is_file():  # Finish without a single edit
                self._save({})
            self.lines = postprocess.render(self.recipe_path, warnings.append, progress)
            self.render = {"state": "done", "warnings": warnings, "at": time.time()}
        except Exception as exc:  # whatever it is, the page must not wait forever
            self.render = {"state": "failed", "error": str(exc) or repr(exc)}
            print(f"studio: error: {exc!r}", file=sys.stderr)
        for warning in warnings:
            print(f"postprocess: warning: {warning}", file=sys.stderr)

    @property
    def result(self):
        return Path(f"{demo_paths.post_prefix(self.demo_dir)}.mp4")

    # --- what the page shows --------------------------------------------------------------

    def state(self):
        recipe = self.recipe()
        cards = recipe.get("cards", {})
        width, height = self.frame
        spots = {}
        for corner in CORNERS:
            geo = camera_geometry(corner, CAMERA_SIZE, self.photo, width, height)
            spots[corner] = {
                "x": (geo.x + geo.canvas / 2) / width,
                "y": (geo.y + geo.canvas / 2) / height,
                "w": (geo.face + 2 * geo.rim) / width,
            }
        defaults = card_defaults(self.spec, demo_paths.slug(self.demo_dir))
        return {
            "slug": demo_paths.slug(self.demo_dir),
            "title": defaults["title"],
            "url": defaults["url"],
            "seconds": self.seconds,
            "frame": self.frame,
            "pauses": self.pauses,
            "scenes": [
                {"start_s": scene.start_s, "title": scene.title}
                for scene in (self.edit_map.scenes if self.edit_map else ())
            ],
            "spots": spots,
            "corner": self.photo[0] if self.photo else DEFAULT_CORNER,
            "clips": sorted(
                (self._clip(entry) for entry in recipe.get("camera", [])), key=lambda c: c["at_s"]
            ),
            "edits": {
                "speed": recipe.get("speed", 1),
                "title": cards["title"].get("title", "") if "title" in cards else None,
                "closing": cards["closing"].get("text", "") if "closing" in cards else None,
                "progress_bar": "progress_bar" in recipe,
                "click_sounds": "click_sounds" in recipe,
            },
            "can_click": self.edit_map is not None,
            "render": self.render,
            "result": str(self.result.resolve()),
        }

    def _clip(self, entry):
        path = self.demo_dir / entry["file"]
        clip_id = path.stem
        if clip_id not in self.pictures:
            self.pictures[clip_id] = camera.probe(path)
        seconds, picture = self.pictures[clip_id]
        cues = postprocess.read_cues(demo_paths.srt(path))
        pending = clip_id in self.writing and not self.writing[clip_id].done()
        return {
            "id": clip_id,
            "at_s": source_time(entry["at"], self.seconds, self.edit_map, "camera.at"),
            "from": entry.get("from", 0.0),
            "to": min(entry.get("to", math.inf), seconds),
            "corner": entry.get("corner", self.photo[0] if self.photo else DEFAULT_CORNER),
            "picture": picture,
            "writing": pending and not cues,
            "note": self.notes.get(clip_id),
            "cues": [[cue.start_s, cue.end_s, cue.text] for cue in cues],
        }


def _switch(settings, key, on):
    if on:
        settings.setdefault(key, {})
    else:
        settings.pop(key, None)


def studio_server(studio):
    secret = new_token()
    page = Path(__file__).with_name("studio.html").read_text(encoding="utf-8")

    class Handler(PageHandler):
        token = secret
        max_upload = MAX_UPLOAD
        protocol_version = "HTTP/1.1"  # a player asks for many ranges; one connection serves them

        def do_GET(self):
            route = self.route
            if route is None:
                self.respond(404, "{}")
                return
            self.server.seen = time.monotonic()
            try:
                if route == "/":
                    self.respond(200, page, "text/html; charset=utf-8")
                elif route == "/state":
                    self.respond_json(200, studio.state())
                elif route == "/video":
                    self.send_file(studio.source, "video/mp4")
                elif route == "/result":
                    self.send_file(studio.result, "video/mp4")
                elif route.startswith("/clip/"):
                    self.send_file(studio.clip_path(route.removeprefix("/clip/")), "video/mp4")
                else:
                    self.respond(404, "{}")
            except PROBLEMS as exc:
                self.respond_json(400, {"error": str(exc)})

        def do_POST(self):
            route = self.route
            if route is None or not self.from_page:
                self.close_connection = True
                self.discard_body()
                self.respond_json(403, {"error": "Invalid request"})
                return
            self.server.seen = time.monotonic()
            try:
                if route == "/record":
                    self.record()
                else:
                    self.act(route, json.loads(self.rfile.read(self.length) or b"{}"))
            except (*PROBLEMS, ValueError, KeyError, TypeError) as exc:
                self.close_connection = True
                self.respond_json(400, {"error": str(exc)})
                return
            self.respond_json(200, studio.state())

        def record(self):
            asked = {key: values[0] for key, values in parse_qs(urlsplit(self.path).query).items()}
            if not 0 < self.length <= MAX_UPLOAD:
                raise camera.CameraError("The recording is empty or too long.")
            with tempfile.NamedTemporaryFile(prefix="studio-") as upload:
                left = self.length
                while left and (chunk := self.rfile.read(min(CHUNK, left))):
                    upload.write(chunk)
                    left -= len(chunk)
                upload.flush()
                if left:
                    raise camera.CameraError("The recording didn't arrive in full. Save it again.")
                studio.add(
                    Path(upload.name), float(asked["at"]), asked["corner"], asked.get("replaces")
                )

        def act(self, route, wanted):
            if route == "/clip":
                studio.change(wanted["id"], wanted)
            elif route == "/remove":
                studio.remove(wanted["id"])
            elif route == "/restore":
                studio.restore(wanted["id"])
            elif route == "/edit":
                studio.edit(wanted)
            elif route == "/finish":
                studio.finish()
            elif route == "/done":
                self.server.done = True
            else:
                raise ValueError("unknown request")

    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:  # another studio is open
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    server.done, server.seen = False, None
    return server, f"http://127.0.0.1:{server.server_port}/{secret}/"


def _whole_ms(seconds):
    """Rounded down: a clip at the very end must not land past the end of the video."""
    return math.floor(seconds * 1000 + 1e-6) / 1000


def wait_for_user(server, studio):
    """Until Done, or until the page has been gone for a while."""
    opened = time.monotonic()
    while not server.done:
        time.sleep(0.3)
        quiet = time.monotonic() - (server.seen or opened)
        busy = studio.render["state"] in ("writing", "running")
        if not busy and quiet > (GONE_S if server.seen else UNSEEN_S):
            return


def main(argv=None):
    parser = argparse.ArgumentParser(prog="studio", description=__doc__.splitlines()[0])
    parser.add_argument("demo", type=Path, help="demos/<slug>")
    parser.add_argument("--no-open", action="store_true", help="print the address, open nothing")
    args = parser.parse_args(argv)
    missing = [tool for tool in ("ffmpeg", "ffprobe", "rsvg-convert") if not shutil.which(tool)]
    if missing:
        print(f"studio: error: install {', '.join(missing)} first", file=sys.stderr)
        return 1
    try:
        studio = Studio(args.demo)
        studio.state()
    except PROBLEMS as exc:
        print(f"studio: error: {exc}", file=sys.stderr)
        return 1
    server, url = studio_server(studio)
    print(f"Studio: {url}", flush=True)
    if not args.no_open:
        webbrowser.open(url)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        wait_for_user(server, studio)
    except KeyboardInterrupt:
        pass
    server.shutdown()
    print("\n".join(studio.lines + [_summary(studio)]), flush=True)
    return 0


def _summary(studio):
    clips = len(studio.recipe().get("camera", []))
    how = "finished" if studio.render["state"] == "done" else "not rendered"
    return f"studio\t{how}\t{clips} camera clips"


if __name__ == "__main__":
    sys.exit(main())
