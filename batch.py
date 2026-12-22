"""One sequential batch with optional durable checkpoints at post boundaries."""
import threading
import sqlite3

import media
import proxy_formats
import storage


class Batch:
    def __init__(self, text, gif=False, kinds=None):
        if not isinstance(text, str) or not text.strip():
            raise media.Problem("Вставьте ссылки на посты, по одной на каждой строке.")
        if len(text.encode('utf-8')) > 1024 * 1024:
            raise media.Problem("Список больше 1 МиБ. Разделите его на части.")
        self.kinds = ["video", "photo", "gif"] if kinds is None else kinds
        if (not isinstance(self.kinds, list) or not self.kinds or
                any(k not in ("photo", "video", "gif") for k in self.kinds)):
            raise media.Problem("Выберите хотя бы один тип медиа.")
        gif = gif and "gif" in self.kinds
        self.filtered = 0
        if gif and not media.FFMPEG:
            raise media.Problem("Для GIF нужен FFmpeg. Выберите MP4 или установите FFmpeg.")
        self.gif = gif
        self.text = text
        self.lines = [(n, line.strip()) for n, line in enumerate(text.splitlines(), 1)
                      if line.strip()]
        self.stop = threading.Event()
        self.pause_requested = threading.Event()
        self.paused = self.suspended = False
        self.checkpoint = None
        self.pool = None
        self.route_error = ""
        self.checkpoint_error = False
        self.lock = threading.Lock()
        self.active = True
        self.cancelled = False
        self.rows = []
        self.saved = self.size = self.failed = self.repeated = 0
        self.current = {}
        self.transfer = None
        self.existing = 0
        self.folder = None
        self.destination_id = None
        self.prefs = storage.DEFAULTS
        self.completed_keys = set()
        self.previous = set()

    def boundary(self):
        if self.pause_requested.is_set() and not self.stop.is_set():
            self.paused = True
            try:
                while self.pause_requested.is_set() and not self.stop.wait(.1):
                    pass
            finally:
                self.paused = False
        if self.stop.is_set():
            raise media.Cancelled("Загрузка отменена.")

    def restore(self, rows):
        for row in rows:
            self.rows.append(row)
            self.failed += bool(row['errors'])
            self.repeated += bool(row.get('duplicate'))
            self.filtered += row.get('filtered', 0)
            for item in row['files']:
                if item['existing']:
                    self.existing += 1
                else:
                    self.saved += 1
                    self.size += item['size']
                self.completed_keys.add(item['variant'])

    def retry(self):
        """Retry only unsuccessful rows. Keep track of media from partial successes."""
        if self.active:
            raise media.Problem("Дождитесь окончания загрузки.")
        failed = {r["line"] for r in self.rows if r["errors"] and not r.get("cancelled")}
        if not failed:
            raise media.Problem("Ошибок для повтора нет.")
        queue = Batch("\n".join(link for n, link in self.lines if n in failed), self.gif, self.kinds)
        queue.previous = self.previous.union(self.completed_keys)
        return queue

    def snapshot(self, offset=0, include_input=False):
        with self.lock:
            if type(offset) is not int or not 0 <= offset <= len(self.rows):
                raise media.Problem("Обновите страницу для получения списка загрузок.")
            current = self.current.copy()
            if self.transfer:
                current['file'] = self.transfer.status
            result = dict(retryIn=self.pool.budget.remaining() if self.pool else 0,
                          routeError=self.route_error, paused=self.paused, pausing=self.pause_requested.is_set(),
                          durable=bool(self.checkpoint) and not self.checkpoint_error,
                          checkpointError=self.checkpoint_error, kinds=self.kinds, filtered=self.filtered, active=self.active, cancelling=self.active and self.stop.is_set(),
                          cancelled=self.cancelled, total=len(self.lines), completed=len(self.rows),
                          saved=self.saved, size=self.size, failed=self.failed, repeated=self.repeated,
                          existing=self.existing, folder=self.folder, byAuthor=self.prefs["byAuthor"],
                          current=current, rows=self.rows[offset:offset+100], gif=self.gif)
            if include_input:
                result['text'] = self.text
            return result

    def _process(self, folder, row, link, seen):
        try:
            ident = media.post_id(link)
        except media.Problem:
            row['errors'].append("Неверная ссылка. Нужен адрес поста в X или Twitter.")
            return
        row['ident'] = ident
        if ident in seen:
            row['duplicate'] = seen[ident]
            return
        seen[ident] = row['line']
        with self.lock:
            self.current = dict(line=row['line'], ident=ident)
        ticket = None
        while self.pool:
            try:
                ticket = self.pool.choose()
                self.route_error = ""
                break
            except proxy_formats.Invalid as exc:
                self.route_error = str(exc)
                self.pause_requested.set()
                self.boundary()
        post = media.routed_lookup(link, self.pool, stop=self.stop, ticket=ticket)
        row['handle'] = post['handle']
        if post['skipped']:
            row['errors'].append("Недоступных вложений — " + str(post['skipped']))
        selected = [(i, item) for i, item in enumerate(post['items']) if item['kind'] in self.kinds]
        row['filtered'] = len(post['items']) - len(selected)
        for pos, (i, item) in enumerate(selected, 1):
            if self.stop.is_set():
                return
            self.boundary()
            # The first option is the highest resolution, then the highest bitrate.
            fmt = 'gif' if self.gif and item['kind'] == 'gif' else None
            variant = storage.variant_key(post, item, item['options'][0], fmt)
            if variant in self.previous:
                row['previous'] = row.get('previous', 0) + 1
                continue
            child = media.Transfer(stop=self.stop, prefs=self.prefs)
            child.destination_id = self.destination_id
            with self.lock:
                self.current = dict(line=row['line'], ident=ident, handle=post['handle'],
                                    item=pos, count=len(selected))
                self.transfer = child
            child.run(folder, post, i, 0, fmt)
            status = child.status
            with self.lock:
                self.transfer = None
                if status['stage'] in ('done', 'existing'):
                    self.completed_keys.add(variant)
                    existing = status['stage'] == 'existing'
                    if existing:
                        self.existing += 1
                    else:
                        self.saved += 1
                        self.size += status['size']
                    relative = (child.destination / status['filename']).relative_to(folder)
                    row['files'].append(dict(name=str(relative), size=status['size'], existing=existing, variant=variant))
                    if status.get('warning'):
                        row['warning'] = status['warning']
                elif status['stage'] != 'cancelled':
                    row['errors'].append("Вложение {} — {}".format(i+1, status['message']))

    def run(self, folder, prefs=None):
        self.prefs = prefs or storage.DEFAULTS
        self.folder = str(folder)
        seen = {r['ident']: r['line'] for r in self.rows if r.get('ident') and not r.get('duplicate')}
        try:
            for n, link in self.lines[len(self.rows):]:
                try:
                    while self.destination_id and storage.destination_id(folder) != self.destination_id:
                        self.route_error = storage.MISSING_FOLDER
                        self.pause_requested.set()
                        self.boundary()
                    if self.route_error == storage.MISSING_FOLDER:
                        self.route_error = ""
                    self.boundary()
                except media.Cancelled:
                    break
                row = dict(line=n, files=[], errors=[])
                try:
                    self._process(folder, row, link, seen)
                except media.Cancelled:
                    pass
                except media.Problem as exc:
                    if not self.stop.is_set():
                        row['errors'].append(str(exc))
                except Exception:
                    row['errors'].append("Не удалось обработать пост.")
                with self.lock:
                    if self.stop.is_set():
                        row['cancelled'] = True
                    if row['errors']:
                        self.failed += 1
                    if row.get('duplicate'):
                        self.repeated += 1
                    self.filtered += row.get('filtered', 0)
                    self.rows.append(row)
                    self.current = {}
                    self.transfer = None
                if self.checkpoint and not self.stop.is_set() and not self.checkpoint_error:
                    try:
                        self.checkpoint.append(len(self.rows), row)
                    except (OSError, sqlite3.Error):
                        self.checkpoint_error = True
        finally:
            if self.checkpoint:
                try:
                    self.checkpoint.close(remove=not self.suspended)
                except OSError:
                    self.checkpoint_error = True
            with self.lock:
                self.active = False
                self.cancelled = self.stop.is_set()
                self.current = {}
                self.transfer = None
