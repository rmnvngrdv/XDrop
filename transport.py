"""HTTP boundary for loopback UI, authenticated JSON commands and media streams."""
from http.server import BaseHTTPRequestHandler
import http.client
import json
from pathlib import Path
import re
import time

import gallery
import collection
import media
from version import VERSION

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {"index.html": "text/html; charset=utf-8", "style.css": "text/css",
          "locales.js": "text/javascript", "app.js": "text/javascript", "logo.svg": "image/svg+xml",
          "folder.svg": "image/svg+xml", "Manrope.ttf": "font/ttf"}


for script in ("feedback", "editor", "pager", "queue", "transfers", "settings", "history", "gallery", "collection",
               "viewer", "proxies", "money", "proxymania", "start"):
    ASSETS[script + ".js"] = "text/javascript"


def index_in(values, i):
    if type(i) is not int or not (0 <= i < len(values)):
        raise media.Problem("Выберите доступный вариант.")
    return values[i]


class Handler(BaseHTTPRequestHandler):
    server_version = "XDropLocal/" + VERSION
    sys_version = ""
    timeout = 30

    def log_message(self, *args):
        pass  # Keep post IDs and download requests out of logs.

    def start_response(self, code, mime, length=None):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
                         "object-src 'none'; form-action 'none'; frame-src 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if length is not None:
            self.send_header("Content-Length", str(length))

    def reply(self, body, code=200, mime="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.start_response(code, mime, len(body))
        self.end_headers()
        self.wfile.write(body)

    def trusted(self):
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        return (host in self.server.hosts and
                self.headers.get("Sec-Fetch-Site", "none") in ("same-origin", "none") and
                (origin is None or origin == "http://" + host))

    def do_GET(self):
        try:
            if not self.trusted():
                return self.reply({}, 403)
            if self.path == "/health":
                return self.reply({"app": "xdrop-local"})
            path = "index.html" if self.path == "/" else self.path[1:]
            if path in ASSETS:
                content = (WEB / path).read_bytes()
                if path == "index.html":
                    self.server.last = time.monotonic()
                    content = content.replace(b"__VERSION__", VERSION.encode())
                    content = content.replace(b"__TOKEN__", self.server.csrf.encode())
                    content = content.replace(b"__LANG__", self.server.preferences_data["language"].encode())
                    content = content.replace(b"__THEME__", self.server.theme.encode())
                return self.reply(content, mime=ASSETS[path])
            local = re.fullmatch(r"/local/(thumb|view)/([0-9a-f]{32})", self.path)
            if local:
                return self.local_file(*local.groups())
            preview = re.fullmatch(r"/(thumb|view)/([a-f0-9]{32})/([0-9]{1,2})/([0-9]{1,3})", self.path)
            if preview:
                return self.preview(*preview.groups())
            return self.reply({}, 404)
        except media.Problem as exc:
            self.reply({"error": str(exc)}, 400)
        except (OSError, http.client.HTTPException):
            self.close_connection = True

    def local_file(self, mode, token):
        try:
            with self.server.gallery.open(self.server.folder, token) as (file, size, mime):
                if mode == 'thumb':
                    thumb = self.server.gallery.thumb(file, mime)
                    if thumb:
                        return self.reply(thumb, mime='image/jpeg')
                    if not mime.startswith("image/"):
                        return self.reply({}, 404)
                header = self.headers.get('Range')
                try:
                    start, end = gallery.byte_range(header, size)
                except ValueError:
                    self.start_response(416, mime, 0)
                    self.send_header('Content-Range', f'bytes */{size}')
                    self.end_headers()
                    return
                self.start_response(206 if header else 200, mime, end-start+1)
                self.send_header('Accept-Ranges', 'bytes')
                if header:
                    self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
                self.end_headers()
                file.seek(start)
                remaining = end-start+1
                while remaining:
                    chunk = file.read(min(media.CHUNK, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (ValueError, FileNotFoundError, PermissionError):
            return self.reply({}, 404)

    def preview(self, mode, key, i, q):
        post = self.server.post(key)
        item = index_in(post["items"], int(i))
        option = index_in(item["options"], int(q))
        video = mode == "view" and item["kind"] != "photo"
        url = item["thumb"] if mode == "thumb" else option["url"]
        byte_range = self.headers.get("Range") if video else None
        if byte_range and not re.fullmatch(r"bytes=\d{1,15}-\d{0,15}", byte_range):
            return self.reply({}, 416)
        with media.via_post(post, None, media.open_media, url, video, byte_range) as stream:
            length = stream.headers.get("Content-Length")
            self.start_response(stream.status, "video/mp4" if video else stream.headers.get_content_type(),
                                int(length) if length and length.isdigit() else None)
            if video:
                self.send_header("Accept-Ranges", "bytes")
                content_range = stream.headers.get("Content-Range", "")
                if re.fullmatch(r"bytes \d+-\d+/\d+", content_range):
                    self.send_header("Content-Range", content_range)
            self.end_headers()
            while True:
                block = stream.read(media.CHUNK)
                if not block:
                    break
                self.wfile.write(block)

    def quit_server(self):
        # A daemon handler can be terminated as soon as the main loop sees
        # stopping. Send the acknowledgement first, excluding new transfers
        # with the same lock used by save.
        with self.server.lock:
            if self.server.collections.writing():
                raise media.Problem(collection.BUSY)
            if not self.server.provider.lock.acquire(False):
                raise media.Problem("Дождитесь завершения запроса к ProxyMania.")
            try:
                active = self.server.active()
                if any(job is not self.server.batch or not job.paused or
                       not job.checkpoint or job.checkpoint_error for job in active):
                    raise media.Problem("Сначала завершите или отмените загрузку.")
                self.close_connection = True
                try:
                    self.reply({"ok": True})
                    self.wfile.flush()
                finally:
                    self.server.stopping = True
            finally:
                self.server.provider.lock.release()


    def do_POST(self):
        try:
            if (not self.trusted() or self.headers.get_content_type() != "application/json" or
                    self.headers.get("X-XDrop-Token") != self.server.csrf or
                    not self.path.startswith("/api/")):
                return self.reply({}, 403)
            length = int(self.headers.get("Content-Length", "-1"))
            limit = 3 * 1024 * 1024 if self.path in ("/api/batch", "/api/proxies") else 16384
            if self.path == "/api/collection":
                limit = 2 * 1024 * 1024  # One chunk of up to 256 annotation records
            if self.path == "/api/proxymania":
                limit = 64 * 1024  # Up to 1,000 selected provider references
            if not (0 < length <= limit):
                return self.reply({"error":"Слишком много текста. Разделите список на части."}, 413)
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                return self.reply({}, 400)
            if self.path == "/api/quit":
                return self.quit_server()
            self.reply(self.server.action(self.path[5:], data))
        except media.Problem as exc:
            self.reply({"error": str(exc)}, 400)
        except (ValueError, RecursionError):
            self.reply({}, 400)
        except OSError:
            self.close_connection = True
