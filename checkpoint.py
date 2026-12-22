"""A single, optional local batch checkpoint. Commit one small row per completed post."""
from contextlib import closing
import fcntl
import json
import sqlite3
from pathlib import Path

import media
import storage


def filename():
    return storage.xdg_root('XDG_DATA_HOME', '.local/share') / 'queue.sqlite3'


def pending():
    path = filename()
    if not path.is_file():
        return None
    try:
        with closing(sqlite3.connect(str(path))) as db:
            first = db.execute('SELECT payload FROM queue WHERE n=0').fetchone()
            if not first:
                return None
            doc = json.loads(first[0])
            done, last = db.execute('SELECT count(*), max(n) FROM queue WHERE n>0').fetchone()
            if (not isinstance(doc, dict) or type(doc.get('total')) is not int or
                    not isinstance(doc.get('folder'), str) or not 0 <= done <= doc['total'] or
                    (done and last != done)):
                return dict(damaged=True)
            return dict(done=done, total=doc['total'], folder=doc['folder'])
    except (OSError, ValueError, KeyError, TypeError, RecursionError, sqlite3.Error):
        return dict(damaged=True)


class Checkpoint:
    def __init__(self):
        self.path = filename()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.guard = (self.path.parent / 'queue.lock').open('a')
        try:
            fcntl.flock(self.guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.guard.close()
            raise media.Problem("Очередь открыта в другом окне XDrop.") from exc

    def close(self, remove=False):
        try:
            if remove:
                self.path.unlink(missing_ok=True)
                Path(str(self.path)+'-journal').unlink(missing_ok=True)
        finally:
            self.guard.close()

    def start(self, batch, folder, prefs):
        if pending():
            raise media.Problem("Сначала продолжите или удалите сохранённую очередь.")
        doc = dict(proxied=bool(batch.pool and batch.pool.mode != "direct"), text=batch.text, kinds=batch.kinds, gif=batch.gif, previous=sorted(batch.previous),
                   total=len(batch.lines), folder=str(folder), prefs={k:v for k,v in prefs.items() if k != "currency"},
                   destination=batch.destination_id)
        with closing(sqlite3.connect(str(self.path))) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS queue(n INTEGER PRIMARY KEY, payload TEXT)')
            db.execute('INSERT INTO queue VALUES (0,?)', (json.dumps(doc,ensure_ascii=False),))

    def append(self, i, row):
        with closing(sqlite3.connect(str(self.path))) as db, db:
            db.execute('INSERT INTO queue VALUES (?,?)', (i,json.dumps(row,ensure_ascii=False)))

    def load(self):
        if not self.path.is_file():
            raise ValueError()
        with closing(sqlite3.connect(str(self.path))) as db:
            rows = []
            for n, value in db.execute('SELECT n,payload FROM queue ORDER BY n'):
                if n != len(rows):
                    raise ValueError()
                rows.append(json.loads(value))
        if not rows or len(rows)-1 > rows[0]['total']:
            raise ValueError()
        return rows[0], rows[1:]
