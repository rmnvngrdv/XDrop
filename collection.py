"""Opt-in transfer of an offline gallery. Never accept a path from a manifest."""
from collections import defaultdict
from contextlib import closing
import hashlib
import os
import re
import secrets
import sqlite3
import threading
import time

import gallery
import media
import storage


REFRESH = 'Обновите галерею и попробуйте ещё раз.'
FORMAT = 'xdrop-collection'
VERSION = 1
CHUNK = 256
MAX_ITEMS = 100000
STALE = 'Коллекция изменилась. Обновите галерею и повторите импорт.'
INVALID = 'Проверьте формат и версию файла коллекции.'
BUSY = 'Дождитесь завершения импорта коллекции.'
EXPIRED = 'Сеанс импорта завершён. Выберите файл заново.'
WRITE_ERROR = 'Не удалось сохранить коллекцию. Проверьте права доступа и свободное место.'


def path_id(salt, author, name):
    relative = author + '/' + name if author else name
    return hashlib.sha256(bytes.fromhex(salt) + os.fsencode(relative)).hexdigest()


def completed_scan(view, root, token):
    try:
        job = view.active_view(root, token)
    except (ValueError, OSError):
        raise media.Problem(REFRESH) from None
    if not job.finished.is_set():
        raise media.Problem('Дождитесь окончания проверки файлов.')
    return job


def export_page(view, root, data):
    offset = data.get('offset', 0)
    if type(offset) is not int or offset < 0:
        raise ValueError()
    with view.lock:
        scan = completed_scan(view, root, data.get('view'))
        total = len(scan.rows)
        if offset >= total or type(data.get('revision')) is not int or data['revision'] != scan.revision:
            raise media.Problem(REFRESH)
        if total > MAX_ITEMS:
            raise media.Problem('В коллекции больше 100 000 файлов.')
        rows = scan.rows[offset:offset+CHUNK]
        revision = scan.revision
    items = []
    for row in rows:
        path = row.path(root)
        if path.parent.is_symlink() or gallery.signature(path.lstat()) != row.stat:
            raise media.Problem(REFRESH)
        items.append(dict(sha256=row.digest, size=row.stat[2], **row.note,
                          pathId=path_id(scan.salt, row.author, row.name)))
    with view.lock:
        if scan is not completed_scan(view, root, data['view']) or scan.revision != revision:
            raise media.Problem(REFRESH)
    return dict(format=FORMAT, version=VERSION, salt=scan.salt, total=total, items=items)


def valid_hex(value, length):
    return isinstance(value, str) and len(value) == length and re.fullmatch('[a-f0-9]+', value)


def checked_item(item):
    if (not isinstance(item, dict) or set(item) != {'size', 'sha256', 'pathId', 'favorite', 'tags'} or
            not valid_hex(item['sha256'], 64) or not valid_hex(item['pathId'], 64) or
            type(item['size']) is not int or not 0 <= item['size'] <= 2**63 - 1 or
            type(item['favorite']) is not bool or not isinstance(item['tags'], list) or
            len(item['tags']) > 12):
        raise ValueError()
    return dict(favorite=item['favorite'], tags=gallery.normalize_tags(item['tags']))


def merged(local, incoming):
    tags = gallery.normalize_tags(local['tags'] + incoming['tags'])
    if len(tags) > 12:
        return None
    return dict(tags=tags, favorite=local['favorite'] or incoming['favorite'])


class Import:
    """One bounded upload. Preview is read-only. Only confirmation can open a writer."""
    def __init__(self, root, data):
        salt, total = data.get('salt'), data.get('total')
        if (set(data) != {'op', 'view', 'format', 'version', 'salt', 'total'} or
                data.get('format') != FORMAT or type(data.get('version')) is not int or
                data['version'] != VERSION or not valid_hex(salt, 32) or type(total) is not int or
                not 1 <= total <= MAX_ITEMS):
            raise ValueError()
        self.root, self.identity = root, storage.destination_id(root)
        if not self.identity:
            raise media.Problem(storage.MISSING_FOLDER)
        self.salt, self.total = salt, total
        self.id = secrets.token_hex(16)
        self.phase = 'upload'
        self.stop = threading.Event()
        self.error = ''
        self.touched = time.monotonic()
        self.report = {}
        self.processed = 0
        self.inputs = defaultdict(dict)
        self.seen = set()
        self.sizes = set()
        self.files = {}
        self.plan = []

    def upload(self, data):
        items = data.get('items')
        if (self.phase != 'upload' or type(data.get('offset')) is not int or
                data['offset'] != len(self.seen) or not isinstance(items, list) or
                not 1 <= len(items) <= CHUNK or len(self.seen) + len(items) > self.total):
            raise ValueError()
        batch = {}
        for item in items:
            note = checked_item(item)
            key = item['pathId']
            if key in self.seen or key in batch:
                raise ValueError()
            batch[key] = (item['size'], item['sha256'], note)
        for key, (size, digest, note) in batch.items():
            self.inputs[size, digest][key] = note
            self.sizes.add(size)
        self.seen.update(batch)
        self.processed = len(self.seen)

    def check(self):
        if self.stop.is_set():
            raise gallery.Stopped()

    def destination(self):
        self.check()
        if self.identity != storage.destination_id(self.root):
            raise media.Problem(STALE)

    def candidates(self, folder):
        for author, name, sig in folder.candidates(self.check, strict=True):
            if sig[2] in self.sizes:
                yield (author, name), sig

    def preview(self, view):
        self.destination()
        self.seen.clear()
        groups = defaultdict(dict)
        with closing(gallery.Directory(self.root, self.identity)) as folder:
            for pair, sig in self.candidates(folder):
                if len(self.files) >= MAX_ITEMS:
                    raise media.Problem('В коллекции больше 100 000 файлов.')
                self.files[pair] = sig
                digest = view.verified.get(sig)
                if digest is None:
                    digest = gallery.verified_digest(folder, *pair, sig, self.check)
                key = (sig[2], digest)
                if key in self.inputs:
                    groups[key][path_id(self.salt, *pair)] = pair
                self.processed += 1
        marks = gallery.annotations(self.check)
        missing = ambiguous = conflicts = changes = 0
        for key, inputs in self.inputs.items():
            self.check()
            found = groups.get(key, {})
            # Reserve all exact relative matches before considering a rename.
            pairs = [(found.pop(pid), inputs.pop(pid)) for pid in inputs.keys() & found.keys()]
            if len(inputs) == len(found) == 1:
                pairs.append((next(iter(found.values())), next(iter(inputs.values()))))
            elif found:
                ambiguous += len(inputs)
            else:
                missing += len(inputs)
            for pair, note in pairs:
                self.check()
                path = self.root.joinpath(*pair)
                ident = gallery.collection_id(dict(path=path, digest=key[1]))
                local = marks.get(ident, gallery.NO_MARKS)
                combined = merged(local, note)
                conflicts += int(combined is None)
                changes += int(combined is not None and combined != local)
                self.plan.append((pair, key[1], ident, local, combined))
        self.destination()
        self.inputs.clear()
        self.seen.clear()
        self.report = dict(matched=len(self.plan), missing=missing, ambiguous=ambiguous,
                           conflicts=conflicts, changes=changes)

    def apply(self, lock):
        self.destination()
        # A new duplicate can change a formerly unique match, even if the
        # originally selected file is intact.
        count = 0
        with closing(gallery.Directory(self.root, self.identity)) as folder:
            for pair, sig in self.candidates(folder):
                if self.files.get(pair) != sig:
                    raise media.Problem(STALE)
                count += 1
        if count != len(self.files):
            raise media.Problem(STALE)
        self.destination()
        with gallery.writer() as db:
            db.execute("CREATE TABLE IF NOT EXISTS restored(key TEXT PRIMARY KEY, size INTEGER, digest TEXT)")
            for pair, digest, ident, local, combined in self.plan:
                self.check()
                file = self.root.joinpath(*pair)
                if file.parent.is_symlink() or gallery.signature(file.lstat()) != self.files[pair]:
                    raise media.Problem(STALE)
                row = db.execute("SELECT favorite, tags FROM marks WHERE key=?", (ident,)).fetchone()
                if gallery.read_note(row) != local:
                    raise media.Problem(STALE)
                db.execute("INSERT INTO restored VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET "
                           "size=excluded.size, digest=excluded.digest WHERE digest<>excluded.digest",
                           (gallery.path_key(file), self.files[pair][2], digest))
                if combined is not None and combined != local:
                    gallery.save_note(db, ident, combined)
                self.processed += 1
            self.destination()
            with lock:
                self.check()
                self.phase = 'committing'

    def status(self):
        if self.error:
            raise media.Problem(self.error)
        return dict(session=self.id, phase=self.phase, total=self.total,
                    processed=self.processed, report=self.report)


class Exchange:
    """Serialize imports per process. Hashing and SQLite work stay outside server locks."""
    def __init__(self, view):
        self.view = view
        self.lock = threading.RLock()
        self.task = None
        self.worker = None

    def writing(self):
        with self.lock:
            return self.task is not None and self.task.phase in ('saving', 'committing')

    def discard(self):
        with self.lock:
            if self.writing():
                raise media.Problem(BUSY)
            if self.task:
                self.task.stop.set()
                self.task = None

    def shutdown(self):
        with self.lock:
            if self.task:
                self.task.stop.set()
            worker = self.worker
        if worker:
            worker.join(timeout=5)

    def expire(self):
        with self.lock:
            if self.task and time.monotonic() - self.task.touched > 900 and not self.writing():
                self.discard()

    def _run(self, task, apply):
        phase, error = 'failed', ''
        try:
            if apply:
                task.apply(self.lock)
                with self.view.lock:
                    known = self.view.verified
                    self.view.reset(keep_positions=True)
                    known.update((task.files[pair], digest) for pair, digest, *_ in task.plan)
                    self.view.verified = known
                phase = 'done'
            else:
                task.preview(self.view)
                phase = 'preview'
        except gallery.Stopped:
            phase = 'cancelled'
        except media.Problem as exc:
            error = str(exc)
        except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError):
            error = WRITE_ERROR if apply else STALE
        finally:
            with self.lock:
                if phase == 'failed' and not error:
                    error = WRITE_ERROR if apply else STALE
                if phase == 'preview' and task.stop.is_set():
                    phase = 'cancelled'
                if phase != 'preview':
                    task.files.clear()
                    task.plan.clear()
                    task.inputs.clear()
                    task.seen.clear()
                    task.sizes.clear()
                task.phase, task.error = phase, error
                task.touched = time.monotonic()

    def _start(self, task, apply):
        task.phase = 'saving' if apply else 'checking'
        task.processed = 0
        self.worker = threading.Thread(target=self._run, args=(task, apply), daemon=True)
        self.worker.start()

    def command(self, root, data):
        op = data.get('op')
        if op == 'export':
            return export_page(self.view, root, data)
        with self.lock:
            self.expire()
            task = self.task
            if op == 'begin':
                if task and task.phase not in ('done', 'cancelled', 'failed'):
                    raise media.Problem('Импорт уже открыт. Завершите его в другой вкладке.')
                with self.view.lock:
                    completed_scan(self.view, root, data.get('view'))
                self.task = Import(root, data)
                return self.task.status()
            if not task or root != task.root or data.get('session') != task.id:
                raise media.Problem(EXPIRED)
            task.touched = time.monotonic()
            if op == 'cancel':
                if task.phase == 'committing':
                    raise media.Problem(BUSY)
                if task.phase in ('checking', 'saving'):
                    task.stop.set()
                elif task.phase != 'done':
                    self.discard()
                    return dict(phase='cancelled')
            elif op == 'append':
                task.upload(data)
            elif op == 'preview' and task.phase == 'upload' and len(task.seen) == task.total:
                self._start(task, False)
            elif (op == 'confirm' and data.get('confirm') is True and task.phase == 'preview'
                  and task.plan and not task.stop.is_set()):
                self._start(task, True)
            elif op != 'status':
                raise ValueError()
            return task.status()
