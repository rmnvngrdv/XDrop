"""One pool and one request budget per running XDrop instance."""
import csv
from email.utils import parsedate_to_datetime
import http.client
import json
import math
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.error import HTTPError

import proxy_formats as fmt
import proxy_net
import storage

NO_ROUTE = 'Нет доступных прокси. Проверьте настройки подключения.'
STALE = 'Настройки прокси изменились. Обновите список или повторите поиск.'
LOCKED = 'Связка ключей недоступна. Разблокируйте её или используйте хранение до выхода.'
BUSY = 'Дождитесь окончания проверки.'
TOO_MANY = 'Слишком много запросов. Попробуйте ещё раз через несколько минут.'
PROBE = 'https://api.fxtwitter.com/'
DAY = 86400


def delay(value, fallback):
    if not value:
        return fallback
    try:
        if value.isascii() and value.isdigit():
            return int(value) if len(value) <= 12 else 10**12
        return max(0, math.ceil(parsedate_to_datetime(value).timestamp() - time.time()))
    except (ValueError, TypeError, OverflowError, OSError):
        return max(fallback, 61)


class Budget:
    """Reserve starts under a lock. Wait outside it and re-evaluate after a throttle."""
    def __init__(self, clock=time.monotonic):
        self.clock, self.next, self.blocked_until = clock, 0, 0
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(12)

    def defer(self, seconds):
        with self.lock:
            self.blocked_until = max(self.blocked_until, self.clock() + seconds)
            self.next = max(self.next, self.blocked_until)

    def remaining(self):
        return max(0, math.ceil(self.blocked_until-self.clock()))

    def long_pause(self):
        with self.lock:
            return self.next - self.clock() > 60

    def take(self, stop):
        if not self.slots.acquire(False):
            raise fmt.Invalid(TOO_MANY)
        try:
            while not stop.is_set():
                with self.lock:
                    now = self.clock()
                    left = self.next - now
                    if left <= 0:
                        self.next = now + 1
                        return True
                if left > 60:
                    raise fmt.Invalid(TOO_MANY)
                stop.wait(min(left, 1))
            return False
        finally:
            self.slots.release()


def secret_tool(action, attribute, key, label, value=b''):
    """Only public lookup attributes go on the command line."""
    cmd = ['secret-tool', action]
    if action == 'store':
        cmd.append('--label=' + label)
    cmd += ['application', 'xdrop-local', attribute, key]
    try:
        p = subprocess.run(cmd, input=value, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, check=True, timeout=12)
        return p.stdout
    except (OSError, subprocess.SubprocessError):
        raise fmt.Invalid(LOCKED) from None


def keyring(action, key, rows=None):
    value = json.dumps(rows).encode() if rows is not None else b''
    raw = secret_tool(action, 'pool', key, 'XDrop proxies', value)
    if action == 'lookup':
        try:
            return json.loads(raw)
        except (ValueError, RecursionError):
            raise fmt.Invalid(LOCKED) from None


def atomic(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data, f)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def identity(r):
    return r['protocol'], r['address'], r['port'], r['login'], r['profile'].split('#')[0]


def public(r):
    return dict(address=fmt.bracket(r['address']), port=r['port'], country=r['country'],
                protocol=r['protocol'], network=r['network'], auth=bool(r['login'] or r['profile']))


class Pool:
    def __init__(self):
        root = storage.xdg_root('XDG_CONFIG_HOME', '.config')
        self.path = root / 'routes.json'
        self.stats = storage.xdg_root('XDG_DATA_HOME', '.local/share') / 'checks.json'
        self.lock, self.budget = threading.RLock(), Budget()
        self.checking = threading.Lock()
        self.revision = secrets.token_hex(12)
        self.rows, self.cool, self.history = {}, {}, {}
        self.mode, self.region, self.fixed = 'direct', '', ''
        self.saved, self.locked = '', False
        self.cursor = 0
        self.cleanup_warning = False
        if self.path.exists():
            try:
                doc = json.loads(self.path.read_text())
                self.mode, self.region = doc['mode'], fmt.country(doc['region'])
                self.fixed, self.saved = doc['fixed'], doc['saved']
                fmt.require(self.mode in ('direct', 'fixed', 'round') and isinstance(self.fixed, str))
                if self.saved:
                    self.restore()
            except (OSError, ValueError, TypeError, KeyError, AttributeError, fmt.Invalid, RecursionError):
                self.mode, self.locked = 'blocked', True
                self.fixed = self.region = ''
                if not isinstance(self.saved, str) or len(self.saved) != 32 or not self.saved.isalnum():
                    self.saved = ''
        try:
            samples = json.loads(self.stats.read_text())
            self.history = {k: [v for v in group if len(v) == 3 and all(type(i) is int for i in v)
                                and v[0] > time.time() - 7*DAY] for k, group in samples.items() if k in self.rows}
        except (ValueError, OSError, AttributeError, TypeError, KeyError, RecursionError):
            pass

    def restore(self):
        fmt.require(isinstance(self.saved, str) and len(self.saved) == 32 and self.saved.isalnum())
        rows = keyring('lookup', self.saved)
        fmt.require(isinstance(rows, dict) and len(rows) <= fmt.LIMIT)
        self.rows = {k: fmt.validate(r) for k, r in rows.items() if isinstance(r, dict)}
        for key, row in self.rows.items():
            origin = rows[key].get('provider')
            if isinstance(origin, str):
                row['provider'] = origin
        fmt.require(len(self.rows) == len(rows))
        self.locked = False

    def commit(self, rows, mode, region, fixed, remember):
        fmt.require(type(remember) is bool and len(rows) <= fmt.LIMIT)
        old = saved = self.saved
        if remember and rows:
            if not old or rows != self.rows:
                saved = secrets.token_hex(16)
                keyring('store', saved, rows)
        else:
            saved = ''
        try:
            atomic(self.path, dict(mode=mode, region=region, fixed=fixed, saved=saved))
        except OSError:
            if saved and saved != old:
                keyring('clear', saved)
            raise
        self.rows, self.mode, self.region, self.fixed = rows, mode, region, fixed
        self.saved, self.cursor, self.locked = saved, 0, False
        self.revision = secrets.token_hex(12)
        self.history = {k: v for k, v in self.history.items() if k in rows}
        self.cool = {k: v for k, v in self.cool.items() if k in rows}
        if old and old != saved:
            try:
                keyring('clear', old)
            except fmt.Invalid:
                self.cleanup_warning = True

    def sync_provider(self, records, revision):
        """Merge selected endpoints without replacing unrelated or manually edited entries."""
        with self.lock:
            if self.locked:
                raise fmt.Invalid(LOCKED)
            if revision != self.revision:
                raise fmt.Invalid(STALE)
            rows = self.rows.copy()
            by_origin = {r['provider']: k for k, r in rows.items() if r.get('provider')}
            changed = []
            for origin, record in records.items():
                key = by_origin.get(origin) or secrets.token_hex(16)
                updated = dict(fmt.validate(record), provider=origin)
                if key in rows and rows[key] != updated:
                    changed.append(key)
                rows[key] = updated
            if len(set(map(identity, rows.values()))) != len(rows):
                raise fmt.Invalid('Этот адрес уже добавлен вручную. Проверьте локальный список.')
            if len(rows) > fmt.LIMIT:
                raise fmt.Invalid(fmt.TOO_MANY)
            if rows != self.rows:
                self.commit(rows, self.mode, self.region, self.fixed, bool(self.saved))
                for key in changed:
                    self.history.pop(key, None)
                    self.cool.pop(key, None)

    def choose(self):
        with self.lock:
            if self.budget.long_pause():
                raise fmt.Invalid(TOO_MANY)
            if self.mode == 'direct':
                return self.revision, ''
            if self.mode == 'fixed':
                options = [self.fixed] if self.fixed in self.rows else []
            elif self.mode == 'round':
                options = [k for k, r in self.rows.items() if not self.region or r['country'] == self.region]
            else:
                options = []
            available = [k for k in options if self.cool.get(k, 0) <= time.monotonic()]
            if available and not shutil.which('curl'):
                raise fmt.Invalid(proxy_net.CURL)
            if any(self.rows[k]['protocol'] == 'vless' for k in available) and not shutil.which('xray'):
                available = [k for k in available if self.rows[k]['protocol'] != 'vless']
                if not available:
                    raise fmt.Invalid(proxy_net.MISSING)
            if not available:
                raise fmt.Invalid(NO_ROUTE)
            k = available[self.cursor % len(available)]
            if self.mode == 'round':
                self.cursor += 1
            return self.revision, k

    def open(self, ticket, url, headers, timeout, direct, probe=False, stop=None):
        rev, k = ticket
        with self.lock:
            if rev != self.revision or (not k and self.mode != 'direct'):
                raise fmt.Invalid(STALE)
            if k:
                if k not in self.rows:
                    raise fmt.Invalid(NO_ROUTE)
                row = self.rows[k]
        try:
            if not k:
                return direct()
            return proxy_net.Stream(row, url, headers, timeout, probe, stop=stop)
        except HTTPError as exc:
            if exc.code == 429 or (exc.headers or {}).get('Retry-After'):
                self.budget.defer(max(15 if exc.code == 429 else 0,
                                      delay((exc.headers or {}).get('Retry-After'), 0)))
            raise
        except (fmt.Invalid, OSError, http.client.HTTPException, ValueError, subprocess.SubprocessError) as exc:
            if not k:
                raise
            if stop and stop.is_set():
                raise fmt.Invalid(proxy_net.FAILED) from None
            with self.lock:
                if k in self.rows:
                    self.cool[k] = time.monotonic() + 60
            if isinstance(exc, fmt.Invalid):
                raise
            raise fmt.Invalid(proxy_net.FAILED) from None

    def check(self, key, delta=False, revision=None):
        if not self.checking.acquire(False):
            raise fmt.Invalid(BUSY)
        try:
            with self.lock:
                fmt.require(isinstance(key, str) and key in self.rows)
                if delta and revision != self.revision:
                    raise fmt.Invalid(STALE)
                ticket = self.revision, key
            self.budget.take(threading.Event())
            start, message, ok = time.monotonic(), '', False
            try:
                with self.open(ticket, PROBE, {}, 10, None, probe=True):
                    ok = True
            except HTTPError as exc:
                exc.close()
                if exc.code == 429:
                    raise fmt.Invalid(TOO_MANY) from None
                # A verified HTTPS response proves reachability, including redirects.
                ok = True
            except fmt.Invalid as exc:
                message = str(exc)
            ms = round((time.monotonic()-start)*1000)
            with self.lock:
                if self.revision != ticket[0]:
                    raise fmt.Invalid(STALE)
                if ok:
                    self.cool.pop(key, None)
                now = int(time.time())
                group = self.history.setdefault(key, [])
                group.append([now, int(ok), ms])
                self.history[key] = [v for v in group if v[0] > now - 7*DAY]
                if self.saved:
                    atomic(self.stats, self.history)
                if delta:
                    return dict(revision=self.revision, row=self.info(key, self.rows[key], now), message=message)
                return dict(self.listing(), message=message)
        finally:
            self.checking.release()

    def info(self, k, r, now):
        group = [v for v in self.history.get(k, []) if v[0] > now - 7*DAY]
        day = [v for v in group if v[0] > now - DAY]
        return dict(public(r), id=k, last=group[-1] if group else None,
                    day=[sum(v[1] for v in day), len(day)], week=[sum(v[1] for v in group), len(group)],
                    cooldown=self.cool.get(k, 0) > time.monotonic())

    def listing(self):
        now = time.time()
        return dict(cleanupWarning=self.cleanup_warning, rows=[self.info(k, r, now) for k, r in self.rows.items()], mode=self.mode,
                    region=self.region, fixed=self.fixed, revision=self.revision, locked=self.locked,
                    remember=bool(self.saved), keyring=bool(shutil.which('secret-tool')),
                    xray=bool(shutil.which('xray')), curl=bool(shutil.which('curl')))

    def imported(self, data, preview):
        records, errors = fmt.parse_rows(data)
        method = data.get('method', 'merge')
        fmt.require(method in ('merge', 'add', 'replace'))
        region = fmt.country(data.get('country', ''))
        rows = self.rows.copy()
        if method == 'replace':
            fmt.require(region and all(r['country'] == region for _, r in records))
            rows = {k: r for k, r in rows.items() if r['country'] != region}
        index = {identity(r): k for k, r in rows.items()}
        seen, duplicates, sample = {}, [], []
        fixed = self.fixed
        for n, r in records:
            identity_key = identity(r)
            old = index.get(identity_key)
            if old or identity_key in seen:
                duplicates.append(n)
            if identity_key in seen:
                if seen[identity_key] != r:
                    errors.append(n)
                continue
            seen[identity_key] = r
            if len(sample) < 5:
                sample.append(dict(public(r), line=n))
            if old and (method == 'add' or rows[old] == r):
                continue
            key = secrets.token_hex(16)
            if old:
                del rows[old]
                if old == fixed:
                    fixed = key
            rows[key] = r
        if len(rows) > fmt.LIMIT:
            raise fmt.Invalid(fmt.TOO_MANY)
        if preview:
            return dict(valid=len(records), duplicates=duplicates, errors=errors,
                        sample=sample, total=len(rows), revision=self.revision)
        fmt.require(records and not errors and (method != 'replace' or data.get('confirm') is True))
        self.commit(rows, self.mode if self.mode != 'blocked' else 'fixed',
                    self.region, fixed, data.get('remember', bool(self.saved)))

    def action(self, data):
        op = data.get('op')
        if op == 'check':
            return self.check(data.get('id'), data.get('delta') is True, data.get('revision'))
        with self.lock:
            if op == 'list':
                return self.listing()
            if data.get('revision') != self.revision:
                raise fmt.Invalid(STALE)
            if op == 'preview':
                return self.imported(data, True)
            if self.locked:
                if op == 'unlock':
                    doc = json.loads(self.path.read_text())
                    fmt.require(doc['saved'] == self.saved and doc['mode'] in ('direct', 'fixed', 'round')
                                and isinstance(doc['fixed'], str))
                    region = fmt.country(doc['region'])
                    self.restore()
                    self.mode, self.region, self.fixed = doc['mode'], region, doc['fixed']
                    self.revision = secrets.token_hex(12)
                    return self.listing()
                if op != 'reset' or data.get('confirm') is not True:
                    raise fmt.Invalid(LOCKED)
                self.commit({}, 'direct', '', '', False)
            elif op == 'import':
                self.imported(data, False)
            elif op == 'set':
                mode, key = data.get('mode'), data.get('fixed', '')
                region = fmt.country(data.get('region', ''))
                fmt.require(mode in ('direct', 'fixed', 'round') and isinstance(key, str))
                if ((mode == 'fixed' and key not in self.rows) or
                        (mode == 'round' and not any(not region or region == r['country'] for r in self.rows.values()))):
                    raise fmt.Invalid(NO_ROUTE)
                self.commit(self.rows, mode, region if mode == 'round' else '',
                            key if mode == 'fixed' else '', data.get('remember', bool(self.saved)))
            elif op in ('copy', 'reveal'):
                key = data.get('id')
                fmt.require(isinstance(key, str) and key in self.rows)
                r = self.rows[key]
                return dict(value=fmt.line(r) if op == 'copy' else r['profile'] or r['password'])
            elif op in ('export', 'delete'):
                keys = data.get('ids')
                fmt.require(isinstance(keys, list) and 0 < len(keys) <= fmt.LIMIT and
                            all(isinstance(k, str) and k in self.rows for k in keys)
                            and len(keys) == len(set(keys)) and data.get('confirm') is True)
                if op == 'export':
                    return dict(value=fmt.export([self.rows[k] for k in keys], data))
                drop = set(keys)
                self.commit({k: r for k, r in self.rows.items() if k not in drop},
                            self.mode, self.region, self.fixed, bool(self.saved))
            else:
                raise fmt.Invalid(fmt.INVALID)
            return self.listing()

    def command(self, data):
        try:
            return self.action(data)
        except (csv.Error, ValueError, TypeError, AttributeError, KeyError, RecursionError, UnicodeError):
            raise fmt.Invalid(fmt.INVALID) from None
        except OSError:
            raise fmt.Invalid('Не удалось сохранить изменения.') from None
