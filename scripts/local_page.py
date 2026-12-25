"""A page of this plugin in the user's own browser, served from this computer only (stdlib).

The voice recorder and the studio use the browser for what a script can't reach: the camera and
the microphone. Every address starts with a secret token, and only the page itself may post.
"""

import json
import re
import secrets
from http.server import BaseHTTPRequestHandler

CHUNK = 1 << 20
POLICY = (
    "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'"
)


def new_token():
    return secrets.token_urlsafe(32)


class PageHandler(BaseHTTPRequestHandler):
    """Subclasses set ``token`` and answer ``self.route`` (the path after it) in do_GET / do_POST."""

    token = ""
    max_upload = 0

    def log_message(self, *_args):
        pass

    def handle(self):
        try:
            super().handle()
        except ConnectionError:
            pass  # the browser closed a connection it no longer needs

    @property
    def route(self):
        """The path after the token, or None for a request that isn't from the page's owner."""
        host = self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
        path = self.path.split("?")[0]
        ours = path == f"/{self.token}" or path.startswith(f"/{self.token}/")
        return path[len(self.token) + 1 :] if host and ours else None

    @property
    def from_page(self):
        return self.headers.get("Origin") == f"http://127.0.0.1:{self.server.server_port}"

    @property
    def length(self):
        value = self.headers.get("Content-Length", "0")
        return int(value) if value.isdigit() else 0

    def respond(self, code, body, mime="application/json"):
        data = body.encode()
        self.start(code, mime, len(data))
        self.wfile.write(data)

    def respond_json(self, code, value):
        self.respond(code, json.dumps(value))

    def start(self, code, mime, length, headers=()):
        self.send_response(code)
        for name, value in (
            ("Content-Type", mime),
            ("Content-Length", str(length)),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
            ("Content-Security-Policy", POLICY),
            *headers,
        ):
            self.send_header(name, value)
        self.end_headers()

    def send_file(self, path, mime):
        """With byte ranges: without them a browser can't seek in a video."""
        size = path.stat().st_size
        asked = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        first, last = 0, size - 1
        if asked and any(asked.groups()):
            if asked[1]:
                first, last = int(asked[1]), min(int(asked[2] or last), last)
            else:
                first = max(0, size - int(asked[2]))
            if first > last:
                self.start(416, mime, 0, [("Content-Range", f"bytes */{size}")])
                return
        partial = [("Content-Range", f"bytes {first}-{last}/{size}")] if asked else []
        self.start(
            206 if asked else 200, mime, last - first + 1, [("Accept-Ranges", "bytes"), *partial]
        )
        try:
            with path.open("rb") as handle:
                handle.seek(first)
                left = last - first + 1
                while left and (chunk := handle.read(min(CHUNK, left))):
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the player moved on to another part

    def discard_body(self):
        """Closing with the body unread makes macOS reset the connection before the client
        reads the response."""
        if 0 < self.length <= self.max_upload:
            self.connection.settimeout(15)
            left = self.length
            while left and (chunk := self.rfile.read(min(CHUNK, left))):
                left -= len(chunk)
