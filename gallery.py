"""Loopback gallery. A browser can only request opaque IDs for indexed downloads."""
from collections import OrderedDict
from contextlib import closing, contextmanager
import hashlib
import heapq
import json
import os
import re
import secrets
import sqlite3
import stat
import subprocess
import tempfile
import threading
import time

import media
import storage

MIME = {'.mp4':'video/mp4', '.gif':'image/gif', '.jpg':'image/jpeg',
        '.png':'image/png', '.webp':'image/webp', '.mp3':'audio/mpeg'}
# Basenames are stripped of leading dots before matching, as in splitext.
MEDIA_SUFFIXES = tuple(MIME)
RENDERERS = threading.BoundedSemaphore(2)


def signature(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


PAGE_SIZE = 24
PAGE_SIZES = (PAGE_SIZE, 48, 96)
VIEW_TIMEOUT = 180
KINDS = {'.mp4': 'video', '.gif': 'gif', '.mp3': 'audio'}
NO_MARKS = dict(favorite=False, tags=[])
DIR_FLAGS = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW


class Stopped(Exception):
    """The last viewer left, or the selected folder changed."""


def path_key(path):
    return hashlib.sha256(os.fsencode(path)).hexdigest()


def reader(path):
    # Scans and import previews must never create a database, even if it
    # disappears between checking the path and connecting.
    return closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=3))


def index_rows(check):
    db = storage.xdg_root('XDG_DATA_HOME', '.local/share') / 'files.sqlite3'
    indexed = {}
    if db.is_file():
        with reader(db) as con:
            for name, size, digest in con.execute("SELECT name, size, digest FROM files"):
                check()
                key = (name, size)
                values = indexed.get(key)
                if values is None:
                    indexed[key] = (digest,)
                elif isinstance(values, set):
                    values.add(digest)
                elif digest not in values:
                    indexed[key] = {values[0], digest}
    return indexed


def restored_rows(check=lambda: None):
    if not collection_path().is_file():
        return {}
    with reader(collection_path()) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='restored'").fetchone():
            return {}
        result = {}
        for key, size, digest in db.execute("SELECT key, size, digest FROM restored"):
            check()
            result[key] = size, digest
        return result


class Directory:
    """Hold the selected root, plus at most 32 direct author folders, per scan."""
    def __init__(self, root, identity):
        self.fd = os.open(root, DIR_FLAGS)
        self.authors = OrderedDict()
        info = os.fstat(self.fd)
        if [info.st_dev, info.st_ino] != identity:
            os.close(self.fd)
            raise OSError("Changed destination")

    def close(self):
        for fd in self.authors.values():
            os.close(fd)
        os.close(self.fd)

    def parent(self, author):
        parent = self.fd
        if author:
            if author not in self.authors:
                if not re.fullmatch(r'[a-zA-Z0-9_]{1,30}', author):
                    raise OSError("Unexpected directory")
                if len(self.authors) == 32:
                    os.close(self.authors.popitem(last=False)[1])
                self.authors[author] = os.open(author, DIR_FLAGS, dir_fd=self.fd)
            parent = self.authors[author]
            self.authors.move_to_end(author)
        return parent

    def open(self, author, name):
        if not name or '/' in name or name in ('.', '..'):
            raise OSError("Unexpected file")
        return os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.parent(author))

    def candidates(self, check, strict=False, author=''):
        """Only regular files directly under the root or one author folder."""
        parent = self.parent(author)
        with os.scandir(parent) as entries:
            for entry in entries:
                check()
                try:
                    if (not author and entry.is_dir(follow_symlinks=False) and
                            re.fullmatch(r'[a-zA-Z0-9_]{1,30}', entry.name)):
                        yield from self.candidates(check, strict, entry.name)
                    elif entry.name.lstrip('.').lower().endswith(MEDIA_SUFFIXES):
                        info = os.lstat(entry.name, dir_fd=parent)
                        if stat.S_ISREG(info.st_mode):
                            yield author, entry.name, signature(info)
                except OSError:
                    # An incomplete inventory cannot disambiguate renamed copies.
                    if strict:
                        raise


def verify_fd(fd, expected):
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or signature(info) != expected:
        raise OSError("Changed file")


def verified_digest(directory, author, name, expected, check):
    fd = directory.open(author, name)
    try:
        verify_fd(fd, expected)
        if expected[2] <= 1024 * 1024:
            chunk = os.read(fd, expected[2] + 1)
            if len(chunk) != expected[2]:
                raise OSError("Incomplete read")
            digest = hashlib.sha256(chunk).hexdigest()
        else:
            with os.fdopen(fd, 'rb', closefd=False) as src:
                digest = storage.digest_file(src, check)
        verify_fd(fd, expected)
        return digest
    finally:
        os.close(fd)


class Positions:
    """Short-lived ordering hints. These are never accepted as file IDs."""
    def __init__(self):
        self.scope = secrets.token_hex(16)
        self.seed = secrets.token_bytes(16)
        self.recent = OrderedDict()

    def marker(self, item):
        key = self.seed + os.fsencode(item.author) + b'/' + os.fsencode(item.name)
        return hashlib.sha256(key).hexdigest()[:32]

    def remember(self, item):
        marker = self.marker(item)
        self.recent[marker] = item.order()
        self.recent.move_to_end(marker)
        if len(self.recent) > 8192:
            self.recent.popitem(last=False)
        return marker

    def locate(self, rows, marker, fallback, done):
        key = self.recent.get(marker)
        if key is None:
            # A long browsing session can evict an older saved position.
            if not done:
                return fallback, False, True
            for index, row in enumerate(rows):
                if self.marker(row) == marker:
                    return index, True, False
            return fallback, False, False
        # Find the insertion point even when the file left the filter.
        low, high = 0, len(rows)
        while low < high:
            mid = (low + high) // 2
            if rows[mid].order() < key:
                low = mid + 1
            else:
                high = mid
        if low == len(rows):
            return low, False, not done
        return low, rows[low].order() == key, False


class Item:
    __slots__ = ('token', 'name', 'stat', 'digest', 'author', 'kind', 'note', 'search', 'tags')

    def __init__(self, name, author, sig, digest, note):
        self.token = None
        self.name, self.author, self.stat, self.digest = name, author, sig, digest
        self.kind = KINDS.get(os.path.splitext(name)[1].lower(), 'photo')
        self.set_note(note)

    def path(self, root):
        return root / self.author / self.name

    def order(self):
        return -self.stat[3], self.author, self.name

    def set_note(self, note):
        self.note = note
        self.tags = tuple(tag.casefold() for tag in note['tags'])
        self.search = ('@' + self.author + ' ' + self.name + ' ' + ' '.join(self.tags)).casefold()

    def public(self, job):
        if self.token is None:
            self.token = secrets.token_hex(16)
            job.by_id[self.token] = self
        return dict(**self.note, id=self.token, name=self.name, size=self.stat[2],
                    stamp=self.stat[3] // 1000000000, author=self.author, kind=self.kind,
                    ext=os.path.splitext(self.name)[1][1:].upper())


class Scan:
    """One append-only, newest-first view, shared by tabs in this process."""
    def __init__(self, root, positions):
        self.root = root
        self.positions = positions
        self.identity = storage.destination_id(root)
        self.stop = threading.Event()
        self.first_page = threading.Event()
        self.finished = threading.Event()
        self.views = {}
        self.legacy = False
        self.rows = []
        self.by_id = {}
        self.filters = OrderedDict()
        self.revision = 0
        self.salt = secrets.token_hex(16)
        self.checked = self.expected = 0
        self.failed = False

    def check(self):
        if self.stop.is_set():
            raise Stopped()

    def page(self, data):
        offset = data.get('offset', 0)
        limit = data.get('limit', PAGE_SIZE)
        anchor, step = data.get('anchor', ''), data.get('step', 0)
        progress = data.get('progress', False)
        query, kind, stars = data.get('query', ''), data.get('kind', ''), data.get('favorites', False)
        if (type(offset) is not int or not 0 <= offset <= 2**53-1 or
                type(limit) is not int or limit not in PAGE_SIZES or type(progress) is not bool or
                not isinstance(anchor, str) or (anchor and not re.fullmatch('[a-f0-9]{32}', anchor)) or
                type(step) is not int or step not in (-1, 0, 1) or (step and not anchor) or
                not isinstance(query, str) or len(query) > 256 or
                kind not in ('', 'photo', 'video', 'audio', 'gif') or type(stars) is not bool):
            raise ValueError()
        query = query.strip().casefold()
        rows = self.rows
        if query or kind or stars:
            # Only inspect newly published rows on subsequent progress polls.
            key = query, kind, stars
            start, result = self.filters.pop(key, (0, []))
            exact = query.startswith('#')
            for i in range(start, len(rows)):
                item = rows[i]
                if (kind and item.kind != kind) or (stars and not item.note['favorite']):
                    continue
                if (query[1:] in item.tags if exact else query in item.search):
                    result.append(item)
            self.filters[key] = len(rows), result
            if len(self.filters) > 4:
                self.filters.popitem(last=False)
            rows = result
        done = self.finished.is_set()
        index, anchored, pending = offset, False, False
        if anchor:
            index, anchored, pending = self.positions.locate(rows, anchor, offset, done)
            if step < 0 or anchored:
                index += step
            if not pending:
                offset = max(0, min(index, len(rows)-1)) // limit * limit
        items = [] if progress or pending else [
            dict(row.public(self), marker=self.positions.remember(row)) for row in rows[offset:offset+limit]]
        return dict(items=items, offset=offset, limit=limit, index=index, anchored=anchored,
                    pending=pending, total=len(rows), available=len(self.rows), revision=self.revision,
                    checked=self.checked, expected=self.expected, done=done,
                    more=offset + len(items) < len(rows))

    def candidate_heap(self, directory, indexed, restored, saved):
        pending, moved = [], {}
        for author, name, sig in directory.candidates(self.check):
            matches = indexed.get((name, sig[2]))
            if restored:
                old = restored.get(path_key(os.path.join(self.root, author, name)))
                if old and old[0] == sig[2] and (not matches or old[1] not in matches):
                    matches = tuple(matches or ()) + (old[1],)
            if matches:
                # The first three fields match Item.order(), including ties.
                pending.append((-sig[3], author, name, sig, matches))
                # A timestamp change moves the saved file in the next scan.
                # This updates only its order hint. File access still requires
                # a verified row and a fresh ID.
                if saved:
                    previous = saved.get((author, name))
                    if previous and previous[1] != -sig[3]:
                        moved[previous[0]] = -sig[3], author, name
        self.check()
        # Prepare the newest rows in linear time. Order the rest on demand
        # as the scan verifies files, so closing early also stops that work.
        heapq.heapify(pending)
        return pending, moved


class Gallery:
    def __init__(self):
        self.current = None
        self.positions = Positions()
        self.folder = None
        self.workers = set()
        self.verified = {}
        self.lock = threading.RLock()
        self.cache_lock = threading.Lock()
        self.cache = OrderedDict()
        self.cache_bytes = 0

    def thumb(self, file, mime):
        """The file descriptor has already been checked against the current index."""
        key = (signature(os.fstat(file.fileno())), mime)
        with self.cache_lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
        result = thumbnail(file, mime)
        if result:
            with self.cache_lock:
                if key not in self.cache:
                    self.cache[key] = result
                    self.cache_bytes += len(result)
                while len(self.cache) > 1024 or self.cache_bytes > 8 * 1024 * 1024:
                    self.cache_bytes -= len(self.cache.popitem(last=False)[1])
        return result

    def _run(self, job):
        try:
            if not job.identity:
                return
            job.check()
            indexed, restored = index_rows(job.check), restored_rows(job.check)
            job.check()
            if not indexed and not restored:
                return
            marks = annotations(job.check)
            with closing(Directory(job.root, job.identity)) as directory:
                with self.lock:
                    job.check()
                    saved = {key[1:]: (marker, key[0]) for marker, key in job.positions.recent.items()}
                pending, moved = job.candidate_heap(directory, indexed, restored, saved)
                del indexed, restored, saved
                if moved:
                    with self.lock:
                        job.check()
                        job.positions.recent.update(moved)
                job.expected = len(pending)
                while pending:
                    job.check()
                    _, author, name, sig, matches = heapq.heappop(pending)
                    try:
                        digest = self.verified.get(sig)
                        if digest is None:
                            digest = verified_digest(directory, author, name, sig, job.check)
                        if digest not in matches:
                            continue
                        note = NO_MARKS
                        if marks:
                            key = collection_id(dict(path=os.path.join(job.root, author, name), digest=digest))
                            note = marks.get(key, NO_MARKS)
                        item = Item(name, author, sig, digest, note)
                        with self.lock:
                            job.check()
                            self.verified[sig] = digest
                            job.rows.append(item)
                            if len(job.rows) == PAGE_SIZE:
                                job.first_page.set()
                    except OSError:
                        continue
                    finally:
                        job.checked += 1
            job.check()
            if storage.destination_id(job.root) != job.identity:
                raise OSError("Destination lost")
            live = {item.stat: item.digest for item in job.rows}
            with self.lock:
                job.check()
                self.verified = live
                with self.cache_lock:
                    for key in list(self.cache):
                        if key[0] not in live:
                            self.cache_bytes -= len(self.cache.pop(key))
        except Stopped:
            pass
        except (sqlite3.Error, OSError, ValueError, TypeError, RecursionError):
            job.failed = True
        finally:
            with self.lock:
                job.first_page.set()
                job.finished.set()
                self.workers.discard(threading.current_thread())

    def reset(self, *, keep_positions=False):
        with self.lock:
            if self.current:
                self.current.stop.set()
            self.current = None
            if not keep_positions:
                self.positions = Positions()
                self.folder = None
            self.verified = {}
            with self.cache_lock:
                self.cache.clear()
                self.cache_bytes = 0

    def shutdown(self):
        self.reset()
        with self.lock:
            workers = list(self.workers)
        for worker in workers:
            worker.join(timeout=3)

    def _start(self, root, refresh):
        job = self.current
        folder = root, storage.destination_id(root)
        if self.folder != folder:
            self.reset()
            self.folder = folder
            job = None
        if (not job or job.stop.is_set() or job.failed or
                (job.finished.is_set() and (refresh or not job.views))):
            if job:
                job.stop.set()
            job = self.current = Scan(root, self.positions)
            thread = threading.Thread(target=self._run, args=(job,), daemon=True)
            self.workers.add(thread)
            thread.start()
        view = secrets.token_hex(16)
        job.views[view] = time.monotonic()
        return job, view

    def active_view(self, root, view):
        job = self.current
        if (not job or job.root != root or job.stop.is_set() or not isinstance(view, str) or
                view not in job.views):
            raise ValueError()
        if job.failed or job.identity != storage.destination_id(root):
            raise OSError("Gallery unavailable")
        job.views[view] = time.monotonic()
        return job

    def _close(self, view):
        job = self.current
        if not job or not isinstance(view, str) or view not in job.views:
            return
        del job.views[view]
        if not job.views and not job.legacy:
            # Release rows, filters and tokens. Keep verified digests and the
            # bounded thumbnail cache for a warm open in the same process.
            job.stop.set()
            self.current = None

    def expire(self):
        with self.lock:
            if self.current:
                cutoff = time.monotonic() - VIEW_TIMEOUT
                for view, touched in list(self.current.views.items()):
                    if touched < cutoff:
                        self._close(view)

    def sync(self, root, view):
        with self.lock:
            try:
                return dict(revision=self.active_view(root, view).revision)
            except (ValueError, OSError):
                return dict(stale=True)

    def command(self, root, data):
        op = data.get('op')
        if not data:
            return dict(items=self.scan(root))
        view = data.get('view')
        if op == 'page' and not data.get('offset'):
            # Wake the first poll when 24 verified rows are available, even
            # during a long scan. Smaller collections wake it on completion.
            # Wait outside the lock so other tabs can still cancel or search.
            with self.lock:
                job = self.active_view(root, view)
            job.first_page.wait(.075)
        with self.lock:
            if op == 'close':
                self._close(view)
                return dict(ok=True)
            if op == 'start':
                job, view = self._start(root, data.get('refresh') is True)
                return dict(view=view, scope=job.positions.scope)
            if op == 'sync':
                return self.sync(root, view)
            if op == 'page':
                return self.active_view(root, view).page(data)
            raise ValueError()

    def scan(self, root):
        """Keep the original complete response for callers without paging."""
        with self.lock:
            job, view = self._start(root, True)
        try:
            job.finished.wait()
            with self.lock:
                rows = self.active_view(root, view).rows
                job.legacy = True
                return [item.public(job) for item in rows]
        finally:
            self.command(root, dict(op='close', view=view))

    def entry(self, root, token):
        with self.lock:
            job = self.current
            item = job.by_id.get(str(token)) if job else None
            if (not item or job.root != root or job.stop.is_set() or job.failed or
                    storage.destination_id(root) != job.identity):
                raise ValueError()
            path = item.path(root)
            if path.parent.is_symlink() or signature(path.lstat()) != item.stat:
                raise ValueError()
            return dict(path=path, root=root, stat=item.stat, digest=item.digest, identity=job.identity, author=item.author)

    def annotate(self, root, data):
        with self.lock:
            record = self.entry(root, data.get('id'))
            saved = update(record, data)
            self.current.by_id[data['id']].set_note(saved)
            self.current.filters.clear()
            self.current.revision += 1
            return dict(saved, revision=self.current.revision)

    @contextmanager
    def open(self, root, token):
        record = self.entry(root, token)
        path = record['path']
        with closing(Directory(root, record['identity'])) as directory:
            with os.fdopen(directory.open(record['author'], path.name), 'rb') as src:
                verify_fd(src.fileno(), record['stat'])
                yield src, record['stat'][2], MIME[path.suffix.lower()]


def thumbnail(file, mime):
    if not media.FFMPEG or mime == "audio/mpeg":
        return None
    fmt = {'video/mp4':'mov', 'image/gif':'gif', 'image/webp':'webp_pipe',
           'image/png':'png_pipe', 'image/jpeg':'jpeg_pipe'}[mime]
    fd = file.fileno()
    args = [media.FFMPEG, '-nostdin', '-loglevel', 'error', '-protocol_whitelist', 'file',
            '-threads', '1', '-f', fmt, '-i', f'/proc/self/fd/{fd}', '-frames:v', '1',
            '-vf', 'scale=480:320:force_original_aspect_ratio=decrease', '-threads', '1',
            '-q:v', '4', '-f', 'image2pipe', '-vcodec', 'mjpeg', 'pipe:1']
    with RENDERERS:
        try:
            run = subprocess.run(args, pass_fds=(fd,), stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=12)
            return run.stdout if run.returncode == 0 and run.stdout else None
        except (OSError, subprocess.TimeoutExpired):
            return None


def byte_range(header, size):
    if not header:
        return 0, size - 1
    match = re.fullmatch(r"bytes=(\d{0,15})-(\d{0,15})", header)
    if not match or not any(match.groups()):
        raise ValueError()
    a, b = match.groups()
    start = int(a) if a else max(0, size-int(b))
    end = min(int(b), size-1) if a and b else size-1
    if not 0 <= start <= end < size:
        raise ValueError()
    return start, end


def collection_id(record):
    return hashlib.sha256(os.fsencode(record['path']) + b'\0' + record['digest'].encode()).hexdigest()


def collection_path():
    return storage.xdg_root('XDG_DATA_HOME', '.local/share') / 'collections.sqlite3'


MARKS = "CREATE TABLE IF NOT EXISTS marks(key TEXT PRIMARY KEY, favorite INTEGER, tags TEXT)"


def read_note(row):
    if not row:
        return NO_MARKS
    tags = json.loads(row[1])
    if row[0] not in (0, 1) or normalize_tags(tags) != tags or len(tags) > 12:
        raise ValueError()
    return dict(favorite=bool(row[0]), tags=tags)


def annotations(check=lambda: None):
    if not collection_path().exists():
        return {}
    with reader(collection_path()) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='marks'").fetchone():
            return {}
        result = {}
        for key, favorite, tags in db.execute('SELECT key, favorite, tags FROM marks'):
            check()
            result[key] = read_note((favorite, tags))
        return result


def normalize_tags(raw):
    if not isinstance(raw, list):
        raise ValueError()
    tags, seen = [], set()
    for tag in raw:
        if (not isinstance(tag, str) or len(tag) > 40 or ',' in tag or
                any(ord(c) < 32 or 0xd800 <= ord(c) <= 0xdfff for c in tag)):
            raise ValueError()
        tag = tag.strip()
        if tag and tag.casefold() not in seen:
            tags.append(tag)
            seen.add(tag.casefold())
    return tags


def save_note(db, ident, note):
    if note['favorite'] or note['tags']:
        db.execute('INSERT OR REPLACE INTO marks VALUES (?,?,?)',
                   (ident, int(note['favorite']), json.dumps(note['tags'], ensure_ascii=False)))
    else:
        db.execute('DELETE FROM marks WHERE key=?', (ident,))


@contextmanager
def writer():
    """Publish a new, complete database only after the transaction succeeds."""
    path = collection_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.exists():
        with closing(sqlite3.connect(str(path), timeout=3)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(MARKS)
            yield db
    else:
        # A failed first write must not leave a schema-less database for
        # older releases. A competing writer must never be overwritten.
        with tempfile.TemporaryDirectory(dir=path.parent, prefix='.collection-') as stage:
            pending = os.path.join(stage, path.name)
            with closing(sqlite3.connect(pending, timeout=3)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(MARKS)
                yield db
            os.link(pending, path)


def update(record, changes):
    ident = collection_id(record)
    with writer() as db:
        note = read_note(db.execute("SELECT favorite, tags FROM marks WHERE key=?", (ident,)).fetchone())
        favorite = changes.get('favorite', note['favorite'])
        tags = normalize_tags(changes.get('tags', note['tags']))
        if type(favorite) is not bool or len(tags) > 12:
            raise ValueError()
        saved = dict(favorite=favorite, tags=tags)
        save_note(db, ident, saved)
        return saved
