#!/usr/bin/env python3
"""XDrop desktop launcher and local HTTP API, standard library only."""
import argparse
import errno
from http.server import ThreadingHTTPServer
import http.client
import json
from pathlib import Path
import secrets
import signal
import sqlite3
import subprocess
import threading
import time
import webbrowser

import naming
import routing
import proxymania
import proxy_formats
import gallery
import collection
import checkpoint
import media
import storage
from batch import Batch
from transport import Handler, WEB, index_in

DEFAULT_PORT = 17843
HOST = "127.0.0.1"
LIVE = {"retry", "checking", "starting", "converting", "saving"}


def default_dir():
    try:
        path = subprocess.check_output(["xdg-user-dir", "DOWNLOAD"], text=True,
                                       timeout=3, stderr=subprocess.DEVNULL).strip()
        if path and Path(path).is_absolute():
            return Path(path) / "XDrop"
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    for name in ("Загрузки", "Downloads"):
        directory = Path.home() / name
        if directory.is_dir():
            return directory / "XDrop"
    return Path.home() / "Downloads" / "XDrop"


def public_data(key, post):
    result = dict(post, key=key, items=[])
    result.pop("_route", None)
    for item in post["items"]:
        options = [{k: v for k, v in q.items() if k != "url"} for q in item["options"]]
        result["items"].append(dict(item, thumb=bool(item["thumb"]), options=options))
    return result


class Server(ThreadingHTTPServer):
    def __init__(self, port, folder):
        super().__init__((HOST, port), Handler)
        self.folder = folder
        self.gallery = gallery.Gallery()
        self.collections = collection.Exchange(self.gallery)
        self.pool = routing.Pool()
        self.provider = proxymania.Panel(self.pool)
        saved = storage.read_preferences()
        self.destination_id = storage.destination_id(folder)
        self.require_folder = saved.get('folder') == str(folder)
        self.theme = saved.get("theme", "light")
        self.preferences_data = storage.options(saved)
        self.expire_history()
        self.default = default_dir().resolve()
        self.hosts = {"{}:{}".format(host, self.server_port) for host in (HOST, "localhost")}
        self.csrf = secrets.token_hex(24)
        self.lock = threading.RLock()
        self.posts = {}
        self.jobs = {}
        self.batch = None
        self.batch_key = None
        self.last = time.monotonic()
        self.stopping = False

    def server_close(self):
        if hasattr(self, 'collections'):
            self.collections.shutdown()
        if hasattr(self, 'gallery'):
            self.gallery.shutdown()
        super().server_close()

    def expire_history(self):
        self.next_prune = time.monotonic() + 3600
        try:
            storage.prune_history(self.preferences_data["days"])
        except (sqlite3.Error, OSError):
            pass  # History operations will report the problem to the user.

    def active(self):
        active = [j for j in self.jobs.values() if j.status["stage"] in LIVE]
        if self.batch and self.batch.active:
            active.append(self.batch)
        return active

    def expire(self):
        for key, (stamp, _) in list(self.posts.items()):
            if time.monotonic() - stamp > 3600:
                del self.posts[key]

    def post(self, key):
        with self.lock:
            self.expire()
            if isinstance(key, str) and key in self.posts:
                return self.posts[key][1]
            raise media.Problem("Срок действия ссылки истёк. Нажмите «Найти медиа» ещё раз.")

    def route_summary(self):
        # Do not expose endpoints, credentials or lookup ids on the home screen.
        pool = self.pool
        with pool.lock:
            missing = ((pool.mode == 'fixed' and pool.fixed not in pool.rows)
                       or (pool.mode == 'round' and not any(
                           not pool.region or r['country'] == pool.region for r in pool.rows.values())))
            return dict(mode=pool.mode, region=pool.region, locked=pool.locked or missing)

    def config(self):
        key = self.batch_key if self.batch and self.batch.active else None
        return dict(route=self.route_summary(), folder=str(self.folder), ffmpeg=bool(media.FFMPEG), batch=key, pending=None if key else checkpoint.pending(),
                    home=str(Path.home()), defaultFolder=str(self.default), theme=self.theme, **self.preferences_data)

    def destination(self, folder, expected=None):
        current = storage.destination_id(folder)
        if folder == self.folder:
            expected = expected or self.destination_id
        if (expected and expected != current) or (not current and self.require_folder and folder == self.folder):
            raise media.Problem(storage.MISSING_FOLDER)
        if current is None:
            try:
                folder.mkdir(parents=True, mode=0o700, exist_ok=True)
            except OSError:
                raise media.Problem(storage.MISSING_FOLDER) from None
            current = storage.destination_id(folder)
            if not current:
                raise media.Problem(storage.MISSING_FOLDER)
        if folder == self.folder:
            self.destination_id = current
        return current

    def launch_batch(self, queue=None, persist=False, discard=False, allow_direct=False, allow_folder=False,
                     retry_of=None):
        folder, prefs = self.folder, self.preferences_data
        if retry_of is not None:
            if retry_of.folder != str(folder) or retry_of.prefs['byAuthor'] != prefs['byAuthor']:
                raise media.Problem("Папка изменилась. Верните папку и способ сортировки из отчёта, чтобы повторить ошибки.")
            self.destination(folder, retry_of.destination_id)
            # Keep the original naming and persistence decisions, even if a
            # second editor has been opened. A later history opt-out wins.
            prefs = dict(retry_of.prefs, history=retry_of.prefs['history'] and prefs['history'],
                         days=prefs['days'])
            persist = retry_of.checkpoint is not None
        lease = None
        try:
            if persist:
                lease = checkpoint.Checkpoint()
                if discard:
                    if not lease.path.exists():
                        raise ValueError()
                    lease.close(remove=True)
                    return dict(ok=True)
                if queue is None:
                    doc, rows = lease.load()
                    if doc.get("proxied") and self.pool.mode == "direct" and not allow_direct:
                        raise media.Problem("Продолжить сохранённую очередь напрямую?")
                    queue = Batch(doc['text'], doc['gif'], doc['kinds'])
                    queue.previous = set(doc['previous'])
                    queue.restore(rows)
                    folder = storage.folder_path(doc['folder'])
                    current = storage.destination_id(folder)
                    if doc.get('destination') and current != doc['destination']:
                        if not current:
                            raise media.Problem(storage.MISSING_FOLDER)
                        if not allow_folder:
                            raise media.Problem(storage.CHANGED_FOLDER)
                        if self.folder == folder:
                            self.destination_id = current
                    queue.destination_id = self.destination(folder, current)
                    prefs = storage.options(doc['prefs'])
                    if len(rows) > len(queue.lines) or any(
                            row.get("line") != queue.lines[i][0] for i, row in enumerate(rows)):
                        raise ValueError()
                    # Respect a later opt-out while preserving the selected output layout.
                    prefs['history'] = prefs['history'] and self.preferences_data['history']
                    prefs['days'] = self.preferences_data['days']
                else:
                    queue.pool = self.pool
                    queue.destination_id = self.destination(folder)
                    lease.start(queue, folder, prefs)
                queue.checkpoint = lease
            if not queue.destination_id:
                queue.destination_id = self.destination(folder)
            key = secrets.token_hex(16)
            queue.pool = self.pool
            queue.folder = str(folder)
            queue.prefs = prefs
            threading.Thread(target=queue.run, args=(folder, prefs), daemon=True).start()
            self.batch, self.batch_key = queue, key
            return {"job": key}
        except Exception as exc:
            if lease:
                lease.close()
            if isinstance(exc, media.Problem):
                raise
            raise media.Problem("Не удалось открыть очередь. Проверьте папку и права доступа.") from exc

    def preferences(self, route, data):
        try:
            if route in ('set_currency', 'set_options'):
                current = self.preferences_data["currency"]
                if data.get("previousCurrency", current) != current:
                    raise media.Problem("Валюта изменена в другой вкладке. Откройте окно заново.")
            if route == 'set_currency':
                # A display-only change must never prune history or modify an active job.
                currency = data.get("currency")
                if currency not in storage.CURRENCIES:
                    raise media.Problem("Проверьте настройки.")
                storage.remember(currency=currency)
                self.preferences_data = dict(self.preferences_data, currency=currency)
                return dict(currency=currency)
            if route == 'set_options':
                if self.active():
                    raise media.Problem("Дождитесь окончания загрузки.")
                prefs = storage.options(dict(data, currency=data.get("currency", current)), strict=True)
                storage.remember(**prefs)
                self.preferences_data = prefs
                self.expire_history()
            elif route == 'set_folder':
                if self.active():
                    raise media.Problem("Дождитесь завершения загрузки перед сменой папки.")
                if self.collections.writing():
                    raise media.Problem(collection.BUSY)
                dest = storage.choose(data.get("path"))
                storage.remember(folder=str(dest))
                self.collections.discard()
                self.gallery.reset()
                self.folder = dest
                self.destination_id = storage.destination_id(dest)
                self.require_folder = True
            else:
                theme = data.get("theme")
                if theme not in ("light", "dark"):
                    raise media.Problem("Выберите светлую или тёмную тему.")
                storage.remember(theme=theme)
                self.theme = theme
        except ValueError as exc:
            raise media.Problem(str(exc)) from exc
        except OSError as exc:
            raise media.Problem("Не удалось сохранить настройки. Проверьте права на папку конфигурации.") from exc
        return self.config()

    def action(self, route, data):
        self.last = time.monotonic()
        if route == "ping":
            state = dict(ok=True, route=self.route_summary(), folder=str(self.folder),
                         theme=self.theme, **self.preferences_data)
            if 'galleryView' in data:
                state['gallery'] = self.gallery.sync(self.folder, data['galleryView'])
            return state
        if route == "browse":
            try:
                return storage.browse(data.get("path"))
            except ValueError as exc:
                raise media.Problem(str(exc)) from exc
        if route == "proxymania":
            try:
                if data.get('op') == 'sync':
                    with self.lock:
                        if any(j is not self.batch or not j.paused for j in self.active()):
                            raise media.Problem("Дождитесь окончания загрузки.")
                        return self.provider.command(data)
                return self.provider.command(data, stopping=lambda: self.stopping)
            except (proxymania.Issue, proxy_formats.Invalid) as exc:
                raise media.Problem(str(exc)) from None
        if route == "proxies":
            try:
                if data.get('op') in ('import', 'delete', 'set', 'reset', 'unlock'):
                    with self.lock:
                        if any(j is not self.batch or not j.paused for j in self.active()):
                            raise media.Problem("Дождитесь окончания загрузки.")
                        return self.pool.command(data)
                return self.pool.command(data)
            except proxy_formats.Invalid as exc:
                raise media.Problem(str(exc)) from None
        if route == "lookup":
            media.post_id(data.get("link"))
            post = media.routed_lookup(data.get("link"), self.pool)
            key = secrets.token_hex(16)
            with self.lock:
                self.expire()
                if len(self.posts) >= 30:
                    del self.posts[next(iter(self.posts))]
                self.posts[key] = (time.monotonic(), post)
            return public_data(key, post)
        if route == "name_preview":
            try:
                name = naming.stem(data.get("template"), data.get("byAuthor") is True, "Example",
                                   "123456", 0, "video", 1920, 1080, "mp4")
                return dict(name=name + ".mp4")
            except ValueError as exc:
                raise media.Problem(str(exc)) from exc
        if route in ("history", "clear_history", "export_history"):
            try:
                with self.lock:
                    if route == "export_history":
                        return dict(csv=storage.export_history(data.get("query", ""), self.preferences_data["days"]))
                    if route == "clear_history":
                        if data.get("confirm") is not True:
                            raise media.Problem("Подтвердите очистку истории.")
                        storage.clear_history()
                        return {"ok": True}
                    return storage.history_page(data.get("query", ""), data.get("before", 0),
                                                self.preferences_data["days"])
            except ValueError as exc:
                raise media.Problem(str(exc)) from exc
            except (sqlite3.Error, OSError) as exc:
                raise media.Problem("Не удалось открыть историю. Проверьте права доступа.") from exc
        if route == "collection":
            try:
                if data.get('op') in ('begin', 'confirm'):
                    with self.lock:
                        if self.stopping:
                            raise media.Problem(collection.EXPIRED)
                        return self.collections.command(self.folder, data)
                return self.collections.command(self.folder, data)
            except ValueError:
                raise media.Problem(collection.INVALID) from None
            except (OSError, sqlite3.Error):
                raise media.Problem(collection.STALE) from None
        if route == "annotate":
            try:
                if self.collections.writing():
                    raise media.Problem(collection.BUSY)
                return self.gallery.annotate(self.folder, data)
            except ValueError as exc:
                raise media.Problem("Проверьте теги или обновите галерею.") from exc
            except (OSError, sqlite3.Error):
                raise media.Problem("Не удалось сохранить изменения.")
        if route == "gallery":
            try:
                if data.get('op') == 'start':
                    with self.lock:
                        if self.stopping:
                            raise ValueError()
                        if ((self.destination_id or self.require_folder) and
                                storage.destination_id(self.folder) != self.destination_id):
                            raise media.Problem(storage.MISSING_FOLDER)
                        return self.gallery.command(self.folder, data)
                return self.gallery.command(self.folder, data)
            except ValueError:
                raise media.Problem("Обновите галерею и попробуйте ещё раз.") from None
            except (sqlite3.Error, OSError):
                raise media.Problem("Не удалось открыть галерею. Проверьте папку загрузок.")
        if route == "folder":
            try:
                with self.lock:
                    folder = self.folder
                    if "local" in data:
                        folder = self.gallery.entry(folder, data['local'])['path'].parent
                    elif "post" in data:
                        post = self.post(data["post"])
                        folder = storage.target(folder, post["handle"], self.preferences_data["byAuthor"])
                    elif "entry" in data:
                        folder = storage.historical_folder(data["entry"], self.preferences_data["days"])
                    elif "job" in data:
                        job = self.jobs.get(str(data["job"]))
                        if not job or job.status["stage"] not in ("done", "existing"):
                            raise media.Problem("Загрузка не найдена. Проверьте папку загрузок.")
                        folder = job.destination
                    elif data.get("report"):
                        if self.batch_key != data["report"] or not self.batch or not self.batch.folder:
                            raise media.Problem("Отчёт устарел. Проверьте путь к папке в отчёте.")
                        folder = Path(self.batch.folder)
                if "entry" not in data:
                    if folder == self.folder or "post" in data:
                        self.destination(self.folder)
                    if "post" in data:
                        folder.mkdir(mode=0o700, exist_ok=True)
                    if not folder.is_dir():
                        raise media.Problem(storage.MISSING_FOLDER)
                subprocess.Popen(["xdg-open", str(folder)], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            except ValueError as exc:
                raise media.Problem(str(exc)) from exc
            except (OSError, sqlite3.Error):
                raise media.Problem("Не получилось открыть папку. Проверьте установку xdg-utils.")
            return {"ok": True}
        with self.lock:
            if route == "config":
                return self.config()
            if route in ("set_theme", "set_folder", "set_options", "set_currency"):
                return self.preferences(route, data)
            if route in ("batch_restore", "batch_discard"):
                if self.stopping or self.active():
                    raise media.Problem("Дождитесь окончания загрузки.")
                return self.launch_batch(persist=True, discard=route == "batch_discard",
                                         allow_direct=data.get('allowDirect') is True,
                                         allow_folder=data.get('allowFolder') is True)
            if route in ("batch", "batch_retry", "save") and (
                    data.get("folder", str(self.folder)) != str(self.folder) or
                    data.get("byAuthor", self.preferences_data["byAuthor"]) != self.preferences_data["byAuthor"]):
                raise media.Problem("Папка изменена в другой вкладке. Проверьте путь перед скачиванием.")
            if route in ("batch", "batch_retry"):
                if self.batch and self.batch.active:
                    raise media.Problem("Список уже загружается. Обновите страницу, чтобы видеть ход загрузки.")
                if self.stopping or len(self.active()) >= 3:
                    raise media.Problem("Дождитесь завершения текущих загрузок.")
                if route == "batch_retry":
                    if not self.batch or self.batch_key != data.get("job"):
                        raise media.Problem("Этот отчёт больше недоступен. Откройте последний список.")
                    return self.launch_batch(self.batch.retry(), retry_of=self.batch)
                queue = Batch(data.get("text"), data.get("gif") is True, data.get("kinds"))
                return self.launch_batch(queue, data.get("persist") is True)
            if route in ("batch_status", "batch_cancel", "batch_pause", "batch_continue"):
                if not self.batch or self.batch_key != data.get("job"):
                    raise media.Problem("Список больше недоступен. Обновите страницу.")
                if route in ("batch_pause", "batch_continue"):
                    if route == "batch_pause":
                        self.batch.pause_requested.set()
                    else:
                        self.batch.pause_requested.clear()
                    return {"ok": True}
                if route == "batch_cancel":
                    self.batch.stop.set()
                    return {"ok": True}
                return self.batch.snapshot(data.get("offset", 0), data.get("input") is True)
            if route == "save":
                if self.stopping or len(self.active()) >= 3:
                    raise media.Problem("Дождитесь завершения текущих загрузок.")
                post = self.post(data.get("key"))
                i, q = data.get("i"), data.get("q")
                item = index_in(post["items"], i)
                index_in(item["options"], q)
                convert = data.get("convert")
                if convert is not None:
                    if not media.FFMPEG:
                        raise media.Problem("Установите FFmpeg и перезапустите XDrop.")
                    if convert != {"gif": "gif", "video": "mp3"}.get(item["kind"]):
                        raise media.Problem("Формат недоступен для этого типа медиа.")
                job = media.Transfer(prefs=self.preferences_data)
                job.destination_id = self.destination(self.folder)
                code = secrets.token_hex(16)
                if len(self.jobs) >= 50:
                    del self.jobs[next(k for k, j in self.jobs.items() if j.status["stage"] not in LIVE)]
                self.jobs[code] = job
                threading.Thread(target=job.run, daemon=True,
                                 args=(self.folder, post, i, q, convert)).start()
                return {"job": code}
            if route in ("progress", "cancel"):
                job = self.jobs.get(str(data.get("job")))
                if not job:
                    raise media.Problem("Загрузка не найдена. Проверьте папку загрузок.")
                if route == "cancel":
                    job.stop.set()
                return job.status
        raise media.Problem("Неизвестная команда.")


def existing(port):
    con = http.client.HTTPConnection(HOST, port, timeout=1)
    try:
        con.request("GET", "/health")
        response = con.getresponse()
        return response.status == 200 and response.read(64) == b'{"app": "xdrop-local"}'
    except (OSError, http.client.HTTPException):
        return False
    finally:
        con.close()


def launch(url):
    print("XDrop — {}   Ctrl+C для выхода".format(url), flush=True)
    if not webbrowser.open(url):
        print("Откройте этот адрес в браузере.", flush=True)


def main():
    parser = argparse.ArgumentParser(description="XDrop — сохранение медиа из X")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="локальный порт")
    parser.add_argument("--output", type=Path, help="куда сохранять файлы")
    parser.add_argument("--no-browser", action="store_true", help="не открывать браузер и не выключаться автоматически")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Номер порта должен быть от 0 до 65535.")
    settings = storage.read_preferences()
    folder = (args.output.expanduser() if args.output else
              Path(settings["folder"]) if settings.get("folder") else default_dir()).resolve()
    try:
        server = Server(args.port, folder)
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        if existing(args.port) and not args.output and not args.no_browser:
            launch("http://{}:{}/".format(HOST, args.port))
            return
        if args.no_browser:
            parser.error("Порт занят. Выберите другой через --port.")
        server = Server(0, folder)
    url = "http://{}:{}/".format(HOST, server.server_port)
    with server:
        server.timeout = .5
        if args.no_browser:
            print(url, flush=True)
        else:
            threading.Thread(target=launch, args=(url,), daemon=True).start()
        signal.signal(signal.SIGTERM, lambda *_: setattr(server, "stopping", True))
        try:
            while not server.stopping:
                server.handle_request()
                server.collections.expire()
                server.gallery.expire()
                if time.monotonic() >= server.next_prune:
                    server.expire_history()
                with server.lock:
                    if (not args.no_browser and time.monotonic()-server.last > 300 and not server.active()
                            and not server.provider.lock.locked() and not server.collections.writing()):
                        break
        except KeyboardInterrupt:
            pass
        finally:
            with server.lock:
                server.stopping = True
                for job in server.active():
                    if job is server.batch and not job.stop.is_set():
                        job.suspended = True
                    job.stop.set()
            end = time.monotonic()+27
            while server.active() and time.monotonic() < end:
                time.sleep(.1)


if __name__ == "__main__":
    main()
