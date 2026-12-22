"""Public X post lookup and local file transfer. Python 3.8+."""
import errno
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
from urllib import error, parse, request

import sqlite3
import storage
import naming
from contextvars import ContextVar
import routing
import proxy_formats

_connection = ContextVar('xdrop_route', default=None)
from version import VERSION


class Problem(Exception):
    """A message suitable for display in the UI."""


class Cancelled(Problem):
    pass


class Transient(Problem):
    """An interrupted operation that can be repeated without replacing files."""
    def __init__(self, message, delay=0):
        super().__init__(message)
        self.delay = delay


def with_retries(operation, stop, announce=None):
    for i, delay in enumerate((2, 5, None)):
        if stop.is_set():
            raise Cancelled("Загрузка отменена.")
        try:
            return operation()
        except Transient as exc:
            if delay is None or exc.delay > 60:
                raise
            seconds = max(delay, exc.delay)
            if announce:
                announce(i + 2, seconds)
            if stop.wait(seconds):
                raise Cancelled("Загрузка отменена.")


def retry_after(exc):
    if exc.code not in (408, 429, 500, 502, 503, 504):
        return None
    value = (exc.headers or {}).get('Retry-After')
    if not value:
        return 15 if exc.code == 429 else 0
    return routing.delay(value, 15 if exc.code == 429 else 0)



INVALID = "Вставьте ссылку на пост из X или Twitter, например x.com/user/status/123456."
POST_HOSTS = {p + d for p in ("", "www.", "mobile.", "m.")
              for d in ("x.com", "twitter.com")}
POST_PATH = re.compile(
    r"/(?:(?:[a-zA-Z0-9_]{1,30}|i/web)/status(?:es)?|statuses|status)/"
    r"([1-9][0-9]{0,19})(?:/(?:video|photo)/[0-9]+)?/?$")
IMAGE_HOST, VIDEO_HOST = "pbs.twimg.com", "video.twimg.com"
NETWORK = (OSError, http.client.HTTPException, ValueError)
FFMPEG = shutil.which("ffmpeg")
MAX_BYTES = 8 * 1024**3
CHUNK = 128 * 1024


def post_id(link):
    if not isinstance(link, str) or len(link) > 4096:
        raise Problem(INVALID)
    link = link.strip()
    if "://" not in link:
        link = "https://" + link
    try:
        parts = parse.urlsplit(link)
    except ValueError:
        raise Problem(INVALID)
    match = POST_PATH.fullmatch(parts.path)
    if parts.scheme not in ("http", "https") or parts.netloc.lower() not in POST_HOSTS or not match:
        raise Problem(INVALID)
    return match.group(1)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get(url, timeout=12, headers=None):
    headers = {"User-Agent": "XDropLocal/" + VERSION, **(headers or {})}

    def direct():
        req = request.Request(url, headers=headers)
        return request.build_opener(request.ProxyHandler({}), NoRedirect()).open(req, timeout=timeout)

    route = _connection.get()
    if not route:
        return direct()
    pool, ticket, stop = route
    try:
        if not pool.budget.take(stop):
            raise Cancelled("Загрузка отменена.")
        return pool.open(ticket, url, headers, timeout, direct, stop=stop)
    except proxy_formats.Invalid as exc:
        if stop.is_set():
            raise Cancelled("Загрузка отменена.") from None
        raise Problem(str(exc)) from None


def routed_lookup(link, pool, stop=None, ticket=None):
    if pool is None:
        return lookup(link, stop=stop)
    stop = stop or threading.Event()
    try:
        ticket = ticket or pool.choose()
    except proxy_formats.Invalid as exc:
        raise Problem(str(exc)) from None
    token = _connection.set((pool, ticket, stop))
    try:
        post = lookup(link, stop=stop)
        post['_route'] = (pool, ticket)
        return post
    finally:
        _connection.reset(token)


def via_post(post, stop, operation, *args):
    if '_route' not in post:
        return operation(*args)
    token = _connection.set((*post['_route'], stop or threading.Event()))
    try:
        return operation(*args)
    finally:
        _connection.reset(token)


def allowed(url, host):
    """No user-supplied host, port, credentials, or redirect target."""
    if not isinstance(url, str) or len(url) > 8192 or re.search(r'[\x00-\x20\\]', url):
        return False
    try:
        u = parse.urlsplit(url)
        return (u.scheme == "https" and u.netloc == host and not u.fragment
                and u.path.startswith("/") and not u.path.startswith("//"))
    except ValueError:
        return False


def fetch_json(url):
    with get(url, 10, {"Accept": "application/json"}) as response:
        body = response.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("metadata too large")
    doc = json.loads(body)
    if not isinstance(doc, dict):
        raise ValueError("bad metadata")
    return doc


def number(value):
    try:
        return max(0, min(int(value), 10**10))
    except (ValueError, TypeError, OverflowError):
        return 0


def image_size(url, size):
    parts = parse.urlsplit(url)
    fmt = parse.parse_qs(parts.query).get("format", [""])[0].lower()
    path = parts.path.rsplit(":", 1)[0]
    suffix = Path(path).suffix.lower()[1:]
    if suffix in ("jpg", "jpeg", "png", "webp", "gif"):
        path = path[:-(len(suffix) + 1)]
        fmt = suffix
    if fmt not in ("jpg", "jpeg", "png", "webp", "gif"):
        fmt = "jpg"
    return "https://{}{}?format={}&name={}".format(IMAGE_HOST, path, fmt, size)


def variants(item):
    result = {}
    sources = (item.get("formats") or []) + (item.get("variants") or []) + [item]
    for v in sources:
        if not isinstance(v, dict):
            continue
        url = v.get("url")
        if not allowed(url, VIDEO_HOST):
            continue
        path = parse.urlsplit(url).path
        if not path.lower().endswith(".mp4"):
            continue
        dims = re.search(r"/(\d{2,5})x(\d{2,5})/", path)
        w, h = (map(int, dims.groups()) if dims else
                (number(v.get("width")), number(v.get("height"))))
        if not w or not h:
            w, h = number(item.get("width")), number(item.get("height"))
        rate = number(v.get("bitrate", v.get("bit_rate")))
        key = (w, h)
        if key not in result or result[key]["bitrate"] < rate:
            result[key] = dict(url=url, width=w, height=h, bitrate=rate, ext="mp4")
    return sorted(result.values(), key=lambda q: (q["width"]*q["height"], q["bitrate"]), reverse=True)


def parse_item(raw):
    obj = dict(raw)
    size = obj.get("size") or {}
    for key in ("width", "height"):
        obj[key] = number(obj.get(key) or size.get(key))
    kind, url = obj.get("type"), obj.get("url")
    if kind in ("image", "photo"):
        if not allowed(url, IMAGE_HOST) or not parse.urlsplit(url).path.startswith("/media/"):
            return None
        original = image_size(url, "orig")
        ext = parse.parse_qs(parse.urlsplit(original).query)["format"][0]
        options = [dict(url=original, width=obj["width"], height=obj["height"], ext=ext)]
        return dict(kind="photo", thumb=image_size(url, "small"), duration=0, options=options)
    if kind not in ("video", "gif", "animated_gif"):
        return None
    options = variants(obj)
    if not options:
        return None
    is_gif = kind != "video" or "/tweet_video/" in options[0]["url"]
    thumb = obj.get("thumbnail_url")
    return dict(kind="gif" if is_gif else "video",
                thumb=thumb if allowed(thumb, IMAGE_HOST) else "",
                duration=number(obj.get("duration")) or number(obj.get("duration_millis")) // 1000,
                options=options)


def unpack(doc, ident, service):
    if service == "VxTwitter":
        if str(doc.get("tweetID")) != ident:
            raise ValueError("unexpected post")
        author = {"name": doc.get("user_name"), "screen_name": doc.get("user_screen_name")}
        post, raw = doc, doc.get("media_extended") or []
    else:
        post = doc.get("status") or doc.get("tweet") or {}
        if str(post.get("id")) != ident:
            raise ValueError("unexpected post")
        author = post.get("author") or {}
        if author.get("protected"):
            raise Problem("Это закрытый аккаунт. Нужна ссылка на общедоступный пост.")
        media = post.get("media") or {}
        raw = media.get("all") or ((media.get("photos") or []) + (media.get("videos") or []))
    handle = str(author.get("screen_name") or "")
    if not re.fullmatch(r"[a-zA-Z0-9_]{1,30}", handle):
        handle = "i"
    items = []
    for entry in raw[:16]:
        if isinstance(entry, dict):
            parsed = parse_item(entry)
            if parsed:
                items.append(parsed)
    return dict(ident=ident, handle=handle, author=str(author.get("name") or handle)[:90],
                text=str(post.get("text") or "")[:500], service=service, items=items,
                skipped=max(0, len(raw)-len(items)))


def lookup(link, stop=None):
    return with_retries(lambda: _lookup(link, stop), stop or threading.Event())


def _lookup(link, stop):
    ident = post_id(link)
    endpoints = [
        ("FxTwitter", "https://api.fxtwitter.com/2/status/" + ident),
        ("VxTwitter", "https://api.vxtwitter.com/i/status/" + ident),
        ("FxTwitter", "https://api.fxtwitter.com/i/status/" + ident),
    ]
    best, codes = None, set()
    delays = []
    for service, url in endpoints:
        if stop is not None and stop.is_set():
            raise Cancelled("Загрузка отменена.")
        try:
            doc = fetch_json(url)
            code = number(doc.get("code"))
            if code >= 400:
                codes.add(code)
                if code == 429:
                    if _connection.get():
                        _connection.get()[0].budget.defer(15)
                    raise Transient(routing.TOO_MANY, 15)
                if code in (401, 403):
                    break
                if code in (408, 429, 500, 502, 503, 504):
                    delays.append(15 if code == 429 else 0)
                continue
            data = unpack(doc, ident, service)
            if data["items"] and not data["skipped"]:
                return data
            if best is None or len(data["items"]) > len(best["items"]):
                best = data
        except error.HTTPError as exc:
            codes.add(exc.code)
            delay = retry_after(exc)
            if delay is not None:
                delays.append(delay)
            exc.close()
            if exc.code in (401, 403):
                break
            if exc.code == 429:
                raise Transient(routing.TOO_MANY, delay)
        except (OSError, http.client.HTTPException):
            delays.append(0)
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
            continue
    if best and best["items"]:
        return best
    if best:
        raise Problem("Пост найден, но в нём нет доступных фото или прямых MP4. Проверьте ссылку на исходный пост.")
    if delays and not codes.intersection({401, 403, 404}):
        message = ("Слишком много запросов. Попробуйте ещё раз через несколько минут." if 429 in codes
                   else "Не удалось получить данные поста. Проверьте интернет или повторите попытку позже.")
        raise Transient(message, max(delays))
    if 429 in codes:
        raise Problem("Слишком много запросов. Попробуйте ещё раз через несколько минут.")
    if codes.intersection({401, 403, 404}):
        raise Problem("Пост недоступен. Проверьте ссылку и убедитесь, что пост открывается без входа в X.")
    raise Problem("Не удалось получить данные поста. Проверьте интернет или повторите попытку позже.")


def open_media(url, video, byte_range=None):
    host = VIDEO_HOST if video else IMAGE_HOST
    if not allowed(url, host):
        raise Problem("Недопустимый адрес файла.")
    headers = {"Range": byte_range} if byte_range else {}
    try:
        stream = get(url, 25, headers)
    except NETWORK as exc:
        delay = 0
        if isinstance(exc, error.HTTPError):
            delay = retry_after(exc)
            exc.close()
        if delay is not None:
            raise Transient("Сервер X не отдал файл. Обновите ссылку или выберите другое качество.", delay) from exc
        raise Problem("Сервер X не отдал файл. Обновите ссылку или выберите другое качество.") from exc
    mime = stream.headers.get_content_type()
    ok = mime in (("video/mp4", "application/octet-stream") if video else
                  ("image/jpeg", "image/png", "image/webp", "image/gif"))
    if not ok or stream.status not in ((200, 206) if byte_range else (200,)):
        stream.close()
        raise Problem("X вернул неожиданный формат файла. Повторите поиск.")
    return stream


def check_signature(chunk, video):
    if video and chunk[4:8] == b"ftyp":
        return "mp4"
    if not video:
        for ext, magic in [("jpg", b"\xff\xd8\xff"), ("png", b"\x89PNG\r\n\x1a\n"),
                           ("gif", b"GIF87a"), ("gif", b"GIF89a")]:
            if chunk.startswith(magic):
                return ext
        if chunk[:4] == b"RIFF" and chunk[8:12] == b"WEBP":
            return "webp"
    raise Problem("Содержимое файла не похоже на ожидаемый формат.")


def publish(temp, folder, stem, ext):
    """Publish without replacing an earlier download, including on FAT drives."""
    for counter in range(10000):
        suffix = " ({})".format(counter) if counter else ""
        dest = folder / (stem + suffix + "." + ext)
        try:
            os.link(temp, dest)
            return dest
        except FileExistsError:
            continue
        except OSError as exc:
            if exc.errno not in (errno.EPERM, errno.ENOTSUP, errno.EXDEV, errno.ENOSYS):
                raise
            try:
                output = dest.open("xb")
            except FileExistsError:
                continue
            try:
                with output, temp.open("rb") as src:
                    shutil.copyfileobj(src, output, CHUNK)
                return dest
            except BaseException:
                dest.unlink(missing_ok=True)
                raise
    raise Problem("Слишком много файлов с таким именем.")


class Transfer:
    def __init__(self, stop=None, prefs=None):
        self.prefs = prefs or storage.DEFAULTS
        self.destination = None
        self.destination_id = None
        self.stop = stop if stop is not None else threading.Event()
        self.status = {"stage": "starting", "size": 0, "total": 0}

    def check(self):
        if self.stop.is_set():
            raise Cancelled("Загрузка отменена.")

    def receive(self, option, video, target):
        self.check()
        with open_media(option["url"], video) as stream:
            total = number(stream.headers.get("Content-Length"))
            if total > MAX_BYTES:
                raise Problem("Размер файла превышает 8 ГиБ.")
            size = 0
            ext = None
            with target.open("xb") as file:
                while True:
                    self.check()
                    try:
                        chunk = stream.read(CHUNK)
                    except NETWORK as exc:
                        self.check()
                        raise Transient("Соединение прервалось. Запустите загрузку ещё раз.") from exc
                    if not chunk:
                        break
                    if not size:
                        ext = check_signature(chunk, video)
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise Problem("Размер файла превышает 8 ГиБ.")
                    file.write(chunk)
                    self.status = dict(stage="saving", size=size, total=total)
            if not size or (total and total != size):
                raise Transient("Получен неполный файл. Повторите загрузку.")
        return ext

    def _convert(self, args, failure):
        self.check()
        args = [FFMPEG, "-nostdin", "-v", "error", "-protocol_whitelist", "file",
                "-threads", "2"] + args
        with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as proc:
            try:
                while proc.poll() is None:
                    self.check()
                    time.sleep(.15)
            finally:
                if proc.poll() is None:
                    proc.kill()
            if proc.returncode:
                raise Problem(failure)

    def convert(self, src, fmt):
        self.status = dict(stage="converting", fmt=fmt)
        dest = src.with_suffix("." + fmt)
        source = ["-f", "mov", "-i", str(src)]
        if fmt == "mp3":
            self._convert(source + ["-map", "0:a:0", "-vn", "-map_metadata", "-1",
                                    "-codec:a", "libmp3lame", "-q:a", "2", str(dest)],
                          "Не удалось получить MP3. Возможно, в видео нет звуковой дорожки.")
        elif fmt == "gif":
            # Two passes keep memory usage low. Palette and input stay in the private temp folder.
            palette = src.with_name("palette.png")
            failure = "Не удалось создать GIF. Попробуйте сохранить исходный MP4."
            self._convert(source + ["-vf", "palettegen", "-frames:v", "1", "-threads", "1",
                                    "-update", "1", str(palette)], failure)
            self._convert(source + ["-i", str(palette), "-filter_complex",
                                    "paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle",
                                    "-loop", "0", "-f", "gif", str(dest)], failure)
        return dest

    def run(self, folder, post, index, quality, convert=None):
        try:
            item = post["items"][index]
            option = item["options"][quality]
            self.check()
            try:
                folder = storage.target(folder, post['handle'], self.prefs['byAuthor'])
            except ValueError as exc:
                raise Problem(str(exc)) from exc
            root = folder.parent if self.prefs['byAuthor'] else folder
            if self.destination_id and storage.destination_id(root) != self.destination_id:
                raise Problem(storage.MISSING_FOLDER)
            if not self.destination_id or folder != root:
                folder.mkdir(mode=0o700, parents=not self.destination_id, exist_ok=True)
            self.destination = folder
            self.status = dict(stage="checking")
            key = storage.variant_key(post, item, option, convert)
            matches = storage.Matches(folder, key, self.check)
            present = matches.find()
            if present:
                self.status = dict(stage="existing", filename=present.name, size=present.stat().st_size)
                return
            self.status = dict(stage="starting")
            with tempfile.TemporaryDirectory(prefix=".xdrop-", dir=str(folder)) as tmp:
                path = Path(tmp) / "media.part"
                def attempt():
                    path.unlink(missing_ok=True)
                    self.status = dict(stage="starting")
                    return via_post(post, self.stop, self.receive, option, item["kind"] != "photo", path)

                def notify(number, seconds):
                    self.status = dict(stage="retry", attempt=number, delay=seconds, retryAt=time.time()+seconds)

                ext = with_retries(attempt, self.stop, notify)
                self.check()
                if convert:
                    path = self.convert(path, convert)
                    ext = convert
                stem = naming.stem(self.prefs.get("template", ""), self.prefs["byAuthor"],
                                   post["handle"], post["ident"], index, item["kind"],
                                   option["width"], option["height"], ext)
                self.check()
                size = path.stat().st_size
                self.status = dict(stage="checking")
                if self.destination_id and storage.destination_id(root) != self.destination_id:
                    raise Problem(storage.MISSING_FOLDER)
                dest, existed = matches.finish(path, stem, ext, publish)
            result = dict(stage="existing" if existed else "done", filename=dest.name, size=size)
            if not existed and self.prefs['history']:
                try:
                    storage.record(post, dest, size, self.prefs['days'])
                except (OSError, sqlite3.Error, ValueError):
                    result['warning'] = "Файл сохранён, но записать его в историю не удалось."
            self.status = result
        except Cancelled as exc:
            self.status = dict(stage="cancelled", message=str(exc))
        except Problem as exc:
            self.status = dict(stage="error", message=str(exc))
        except OSError as exc:
            msg = ("Недостаточно места на диске." if exc.errno == errno.ENOSPC else
                   "Не удалось записать файл. Проверьте права доступа к папке загрузки.")
            self.status = dict(stage="error", message=msg)
        except Exception:
            self.status = dict(stage="error", message="Ошибка при сохранении. Повторите попытку.")
