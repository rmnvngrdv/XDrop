"""XDG preferences and local matches for completed downloads (Linux)."""
from contextlib import contextmanager, closing
import fcntl
import hashlib
import csv
import io
import naming
import json
import os
from pathlib import Path
import re
import time
import sqlite3
import tempfile
from urllib.parse import urlsplit


def xdg_root(name, fallback):
    path = Path(os.environ.get(name, ""))
    return (path if path.is_absolute() else Path.home() / fallback) / "xdrop-local"


def read_preferences():
    try:
        prefs = json.loads((xdg_root("XDG_CONFIG_HOME", ".config") / "settings.json").read_text("utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(prefs, dict):
        return {}
    folder = prefs.get("folder")
    if not isinstance(folder, str) or not folder.startswith("/") or "\x00" in folder:
        prefs.pop("folder", None)
    if prefs.get("theme") not in ("dark", "light"):
        prefs.pop("theme", None)
    return prefs


def remember(**changes):
    root = xdg_root("XDG_CONFIG_HOME", ".config")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    prefs = read_preferences()
    prefs.update(changes)
    with tempfile.NamedTemporaryFile(dir=root, mode="w", encoding="utf-8", delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(prefs, f, ensure_ascii=False)
            f.flush()
            os.replace(temp, root / "settings.json")
        finally:
            temp.unlink(missing_ok=True)


def folder_path(value):
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError("Укажите полный путь к папке.")
    if value == "~" or value.startswith("~/"):
        value = os.path.expanduser(value)
    path = Path(value)
    if not path.is_absolute():
        raise ValueError("Начните путь с «/» или «~/».")
    try:
        return path.resolve()
    except (RuntimeError, OSError, ValueError):
        raise ValueError("Путь недоступен. Проверьте имя папки.")


def browse(value):
    path = folder_path(value)
    # Do not create anything until the user explicitly chooses the destination.
    if not path.exists():
        return dict(path=str(path), parent=str(path.parent), folders=[], create=True)
    try:
        with os.scandir(path) as listing:
            names = []
            for entry in listing:
                try:
                    if not entry.name.startswith(".") and entry.is_dir():
                        names.append(entry.name)
                except OSError:
                    continue
        names.sort(key=str.casefold)
    except OSError:
        raise ValueError("Папка не открывается. Проверьте путь и права доступа.")
    return dict(path=str(path), parent=str(path.parent), folders=names)


CHANGED_FOLDER = "Диск или папка изменились. Продолжить загрузку в новую папку по прежнему пути?"
MISSING_FOLDER = "Папка загрузки недоступна или изменилась. Подключите диск или снова выберите папку."


def destination_id(folder):
    try:
        info = folder.stat()
        if folder.is_dir() and not folder.is_symlink():
            return [info.st_dev, info.st_ino]
    except OSError:
        pass
    return None


def choose(value):
    dest = folder_path(value)
    try:
        dest.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=dest, prefix=".xdrop-test-"):
            pass
    except OSError:
        raise ValueError("Не удалось записать файл в эту папку. Проверьте путь и права доступа.")
    return dest


def variant_key(post, item, option, convert):
    # X's media paths are shared by the metadata providers. Ignore query tags.
    url = urlsplit(option["url"])
    source = url.path
    parts = [post["ident"], source, convert or option["ext"]]
    if not convert and item["kind"] == "video":
        parts.extend((option['width'], option['height']))
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def fingerprint(path, check):
    with path.open('rb') as src:
        return digest_file(src, check)


def digest_file(src, check):
    h = hashlib.sha256()
    while True:
        check()
        chunk = src.read(1024*1024)
        if not chunk:
            return h.hexdigest()
        h.update(chunk)


@contextmanager
def folder_lock(folder, check):
    """Serialize final publication by multiple XDrop processes without locking the network."""
    try:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        yield
        return
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
        except OSError:  # Some external filesystems do not provide advisory locks.
            pass
        check()
        yield
    finally:
        os.close(fd)


class Matches:
    """One pointer to the last verified file for each destination and media variant."""
    def __init__(self, folder, variant, check):
        self.folder = folder
        self.key = hashlib.sha256(os.fsencode(folder) + b'\0' + variant.encode()).hexdigest()
        self.check = check
        self.root = xdg_root("XDG_DATA_HOME", ".local/share")

    @contextmanager
    def db(self):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(str(self.root / "files.sqlite3"), timeout=3)) as con:
            with con:
                con.execute("CREATE TABLE IF NOT EXISTS files "
                            "(key TEXT PRIMARY KEY, name TEXT, size INTEGER, digest TEXT)")
                yield con

    def find(self):
        try:
            with self.db() as con:
                row = con.execute("SELECT name, size, digest FROM files WHERE key=?", (self.key,)).fetchone()
            if row:
                name, size, expected = row
                if isinstance(name, str) and Path(name).name == name:
                    path = self.folder / name
                    if (not path.is_symlink() and path.is_file() and path.stat().st_size == size
                            and fingerprint(path, self.check) == expected):
                        return path
        except (OSError, sqlite3.Error, ValueError):
            pass
        return None

    def finish(self, temp, stem, ext, publish):
        size = temp.stat().st_size
        digest = fingerprint(temp, self.check)
        with folder_lock(self.folder, self.check):
            # Also recognize older XDrop files with no index entry. Never trust
            # the filename alone, and never replace a different existing file.
            dest = None
            for i in range(10000):
                suffix = " ({})".format(i) if i else ""
                path = self.folder / (stem + suffix + "." + ext)
                try:
                    if path.is_symlink():
                        continue
                    if not path.exists():
                        break
                    if path.is_file() and path.stat().st_size == size and fingerprint(path, self.check) == digest:
                        dest = path
                        break
                except OSError:
                    continue
            self.check()
            existed = dest is not None
            if not existed:
                dest = publish(temp, self.folder, stem, ext)
            try:
                with self.db() as con:
                    con.execute("INSERT OR REPLACE INTO files VALUES (?,?,?,?)",
                                (self.key, dest.name, size, digest))
            except (OSError, sqlite3.Error):
                # Byte comparison above still avoids copies on a read-only profile.
                pass
            return dest, existed


# These defaults keep the pre-1.3 behaviour until the user opts in.
CURRENCIES = ("auto", "RUB", "USD", "CNY")
DEFAULTS = dict(language="ru", currency="auto", byAuthor=False, history=False, days=30)


def options(data, strict=False):
    result = {}
    for key, default in DEFAULTS.items():
        value = data.get(key)
        valid = type(value) is type(default)
        if key == "language":
            valid = valid and value in ("ru", "en", "zh-CN")
        if key == "currency":
            valid = valid and value in CURRENCIES
        if key == "days":
            valid = valid and value in (0, 30)
        if not valid and strict:
            raise ValueError("Проверьте настройки.")
        result[key] = value if valid else default
    if "template" in data:
        try:
            result["template"] = naming.validate(data["template"])
        except ValueError:
            if strict:
                raise
    return result


def target(root, handle, grouped):
    """Only a single, validated handle may become a directory component."""
    if not grouped:
        return root
    if not isinstance(handle, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,30}", handle):
        raise ValueError("Не удалось определить папку автора.")
    child = root / handle
    if child.is_symlink():
        raise ValueError("Папка автора оказалась символической ссылкой. Выберите другую папку.")
    return child


def history_path():
    return xdg_root("XDG_DATA_HOME", ".local/share") / "history.sqlite3"


@contextmanager
def journal(days):
    path = history_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(path), timeout=3)) as con, con:
        con.row_factory = sqlite3.Row
        con.create_function("fold", 1, str.casefold)
        con.execute("PRAGMA secure_delete=ON")
        con.execute("CREATE TABLE IF NOT EXISTS downloads ("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT, stamp INTEGER NOT NULL, "
                    "author TEXT NOT NULL, post TEXT NOT NULL, folder TEXT NOT NULL, "
                    "name TEXT NOT NULL, size INTEGER NOT NULL)")
        con.execute("CREATE INDEX IF NOT EXISTS by_date ON downloads(stamp)")
        if days:
            con.execute("DELETE FROM downloads WHERE stamp < ?", (int(time.time()) - days*86400,))
        yield con


def prune_history(days):
    if days and history_path().is_file():
        with journal(days):
            pass


def record(post, dest, size, days):
    with journal(days) as con:
        con.execute("INSERT INTO downloads(stamp,author,post,folder,name,size) VALUES (?,?,?,?,?,?)",
                    (int(time.time()), post["handle"], post["ident"], str(dest.parent), dest.name, size))


def history_rows(con, query, before=0, page=False):
    # A direct keyset range lets SQLite seek to the boundary even on late pages.
    clauses, values = [], []
    if before:
        clauses.append("id < ?")
        values.append(before)
    term = query.strip().casefold()
    if term:
        clauses.append("instr(fold('@' || author || ' ' || post || ' ' || name), ?) > 0")
        values.append(term)
    where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
    limit = ' LIMIT 31' if page else ''
    return con.execute("SELECT * FROM downloads" + where + " ORDER BY id DESC" + limit, values)


def history_page(query, before, days):
    if (not isinstance(query, str) or len(query) > 256 or type(before) is not int
            or not 0 <= before < 2**63):
        raise ValueError("Проверьте параметры поиска.")
    if not history_path().exists():
        return dict(items=[], more=False)
    with journal(days) as con:
        rows = history_rows(con, query, before, page=True).fetchall()
        return dict(items=[dict(r) for r in rows[:30]], more=len(rows)>30)


def historical_folder(row_id, days):
    if type(row_id) is int and 0 < row_id < 2**63 and history_path().exists():
        with journal(days) as con:
            row = con.execute("SELECT folder FROM downloads WHERE id=?", (row_id,)).fetchone()
            if row:
                folder = Path(row["folder"])
                if folder.is_absolute() and folder.is_dir():
                    return folder
    raise ValueError("Папка недоступна или запись уже удалена.")


def clear_history():
    # The matches database and the files themselves are deliberately separate.
    if history_path().exists():
        with journal(0) as con:
            con.execute("DELETE FROM downloads")


def export_history(query, days):
    output = io.StringIO(newline="")
    writer = csv.writer(output, quoting=csv.QUOTE_ALL)
    writer.writerow(["saved_utc", "author", "post_url", "filename", "folder", "bytes"])

    def cell(text):
        # A user-supplied filename must not become a spreadsheet formula.
        return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text

    if not isinstance(query, str) or len(query)>256:
        raise ValueError("Проверьте параметры поиска.")
    if history_path().exists():
        with journal(days) as con:
            rows = history_rows(con, query)
            for row in rows:
                writer.writerow([time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(row["stamp"])),
                                 cell(row["author"]), 'https://x.com/i/status/' + row['post'],
                                 cell(row['name']), cell(row['folder']), row['size']])
    return output.getvalue()
