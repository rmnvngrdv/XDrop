"""Loopback gallery. A browser can only request opaque IDs for indexed downloads."""
from collections import OrderedDict
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import subprocess
import threading

import media
import storage

MIME = {'.mp4':'video/mp4', '.gif':'image/gif', '.jpg':'image/jpeg',
        '.png':'image/png', '.webp':'image/webp', '.mp3':'audio/mpeg'}
RENDERERS = threading.BoundedSemaphore(2)


def signature(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def candidates(root):
    with os.scandir(root) as entries:
        for entry in entries:
            if entry.is_file(follow_symlinks=False):
                yield Path(entry.path)
            elif entry.is_dir(follow_symlinks=False) and re.fullmatch(r"[a-zA-Z0-9_]{1,30}", entry.name):
                try:
                    with os.scandir(entry.path) as nested:
                        for item in nested:
                            if item.is_file(follow_symlinks=False):
                                yield Path(item.path)
                except OSError:
                    continue


class Gallery:
    def __init__(self):
        self.key = secrets.token_bytes(32)
        self.entries = {}
        self.lock = threading.Lock()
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

    def scan(self, root):
        db = storage.xdg_root('XDG_DATA_HOME', '.local/share') / 'files.sqlite3'
        if not root.is_dir() or not db.is_file():
            self.entries = {}
            return []
        indexed = {}
        with closing(sqlite3.connect(str(db))) as con:
            for name, size, digest in con.execute("SELECT name, size, digest FROM files"):
                indexed.setdefault((name, size), set()).add(digest)
        result = []
        marks = annotations()
        current = {}
        for path in candidates(root):
            ext = path.suffix.lower()
            if ext not in MIME:
                continue
            try:
                st = path.lstat()
            except OSError:
                continue
            matches = indexed.get((path.name, st.st_size))
            if not matches or not stat.S_ISREG(st.st_mode):
                continue
            token = hashlib.blake2b(os.fsencode(path), key=self.key, digest_size=16).hexdigest()
            previous = self.entries.get(token)
            if previous and previous['stat'] == signature(st) and previous['digest'] in matches:
                digest = previous['digest']
            else:
                try:
                    digest = storage.fingerprint(path, lambda: None)
                except OSError:
                    continue
                if digest not in matches:
                    continue
            current[token] = dict(path=path, root=root, stat=signature(st), digest=digest)
            category = {'.mp4':'video', '.gif':'gif', '.mp3':'audio'}.get(ext, 'photo')
            note = marks.get(collection_id(current[token]), dict(favorite=False, tags=[]))
            result.append(dict(**note, id=token, name=path.name, size=st.st_size, stamp=int(st.st_mtime),
                               author=path.parent.name if path.parent != root else '',
                               kind=category, ext=ext[1:].upper()))
        live = {record['stat'] for record in current.values()}
        with self.cache_lock:
            for key in list(self.cache):
                if key[0] not in live:
                    self.cache_bytes -= len(self.cache.pop(key))
        self.entries = current
        return sorted(result, key=lambda item:item['stamp'], reverse=True)

    def entry(self, root, token):
        record = self.entries.get(str(token))
        if not record or record['root'] != root:
            raise ValueError()
        path = record['path']
        if path.parent.is_symlink() or signature(path.lstat()) != record['stat']:
            raise ValueError()
        return record

    @contextmanager
    def open(self, root, token):
        record = self.entry(root, token)
        path = record['path']
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as file:
            info = os.fstat(fd)
            if signature(info) != record['stat'] or not stat.S_ISREG(info.st_mode):
                raise ValueError()
            yield file, info.st_size, MIME[path.suffix.lower()]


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


def annotations():
    if not collection_path().exists():
        return {}
    with closing(sqlite3.connect(str(collection_path()))) as db:
        return {key:dict(favorite=bool(favorite), tags=json.loads(tags))
                for key, favorite, tags in db.execute('SELECT key, favorite, tags FROM marks')}


def update(record, changes):
    ident = collection_id(record)
    with closing(sqlite3.connect(str(collection_path()))) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS marks(key TEXT PRIMARY KEY, favorite INTEGER, tags TEXT)")
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT favorite, tags FROM marks WHERE key=?", (ident,)).fetchone()
        favorite = changes.get('favorite', bool(row and row[0]))
        raw = changes.get('tags', json.loads(row[1]) if row else [])
        if type(favorite) is not bool or not isinstance(raw, list):
            raise ValueError()
        tags, seen = [], set()
        for tag in raw:
            if not isinstance(tag, str) or len(tag) > 40 or ',' in tag or any(ord(c)<32 for c in tag):
                raise ValueError()
            tag = tag.strip()
            if tag and tag.casefold() not in seen:
                tags.append(tag)
                seen.add(tag.casefold())
        if len(tags)>12:
            raise ValueError()
        if favorite or tags:
            db.execute('INSERT OR REPLACE INTO marks VALUES (?,?,?)',
                       (ident, int(favorite), json.dumps(tags, ensure_ascii=False)))
        else:
            db.execute('DELETE FROM marks WHERE key=?', (ident,))
        return dict(favorite=favorite, tags=tags)
