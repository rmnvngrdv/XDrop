"""Optional ProxyMania v2 account. Credentials and API URLs stay in this process."""
from collections import deque
from contextlib import closing, contextmanager
from decimal import Decimal
import fcntl
import hashlib
import http.client
import ipaddress
import math
import json
import re
import secrets
import shutil
import sqlite3
import threading
import time
from urllib.parse import quote, urlencode

import proxy_formats as fmt
import rates
import routing
import storage

HOST = 'proxymania.dev'
GET = {'get_balance', 'get_catalog', 'get_proxies', 'get_price', 'buy_proxies',
       'get_order', 'check_proxies'}
POST = {'set_comment', 'set_ipauth', 'renew'}
TYPES = ('ipv4shared', 'ipv4', 'ipv6', 'isp', 'mobile')
LIMIT = 8 * 1024 * 1024
INVALID = 'Проверьте параметры операции.'
BAD = 'Не удалось прочитать ответ ProxyMania.'
ACCESS = 'Проверьте ключ и доступ к API ProxyMania.'
OFFLINE = 'Нет связи с ProxyMania. Проверьте подключение.'
REFUSED = 'ProxyMania отклонила запрос. Обновите данные.'
WAIT = 'Достигнут лимит проверок. Повторите позже.'
STALE = 'Данные изменились. Обновите кабинет и повторите расчёт.'
PENDING = 'Сначала проверьте предыдущий заказ. Повторная оплата заблокирована.'
FUNDS = 'Недостаточно средств на балансе ProxyMania.'
UNSUPPORTED = 'Операция недоступна для выбранных прокси.'
BUSY = 'Дождитесь завершения запроса к ProxyMania.'
LOCAL = 'Не удалось открыть журнал заказов. Проверьте права на папку данных.'
UNKNOWN = 'Результат не подтверждён. Проверьте заказ перед повторной оплатой.'
CHANGED = 'Обновите список в кабинете и проверьте результат операции.'
SAVE_ERROR = 'Не удалось сохранить ключ. Кабинет подключён только до выхода.'
CLEAR_ERROR = 'Не удалось удалить ключ. Разблокируйте связку и повторите попытку.'
ORPHAN = 'Запись могла остаться в связке. Проверьте XDrop ProxyMania в менеджере паролей.'
KEY_PATTERN = re.compile(r'[A-Za-z0-9._~:+=\-]{6,256}')
DENIED = {'insufficient funds': FUNDS, 'wrong key': ACCESS, 'check limit': WAIT,
          'order not found': UNKNOWN, 'not enough proxies': 'Сейчас недостаточно прокси.',
          'price unavailable': 'Цена недоступна. Повторите позже.'}


class Issue(Exception):
    """Only predefined messages may cross the localhost boundary."""


class NotFound(Issue):
    """The provider explicitly reports no order for a request ID."""


def need(ok, message=INVALID):
    if not ok:
        raise Issue(message)


def number(n, minimum=1):
    need(type(n) is int and minimum <= n <= 2**53-1, BAD)
    return n


def amount(n):
    need(type(n) in (int, Decimal) and 0 <= n < 10**12, BAD)
    value = Decimal(n)
    need(value == value.quantize(Decimal('.01')), BAD)
    return value


def text(s, limit=200):
    need(isinstance(s, str) and len(s) <= limit and all(c.isprintable() for c in s), BAD)
    return s


def code(value):
    need(isinstance(value, str) and re.fullmatch('[a-zA-Z0-9_-]{1,32}', value), BAD)
    return value


def identity(item):
    return code(item['type']) + '/' + code(item['country'])


def items(doc):
    values = doc['items']
    need(isinstance(values, list) and all(isinstance(v, dict) for v in values), BAD)
    return values


def request(key, method, params, body):
    """A fresh direct TLS connection per call. No redirects, cookies or retries."""
    need(method in GET | POST and (body is not None) == (method in POST))
    path = '/api/v2/' + method + '/' + quote(key, safe='')
    if params:
        path += '?' + urlencode(params)
    payload = json.dumps(body).encode() if body is not None else None
    headers = {'Accept': 'application/json', 'Cache-Control': 'no-store'}
    if payload is not None:
        headers['Content-Type'] = 'application/json'
    try:
        with closing(http.client.HTTPSConnection(HOST, timeout=35 if method == 'check_proxies' else 20)) as conn:
            conn.request('POST' if body is not None else 'GET', path, payload, headers)
            with conn.getresponse() as reply:
                if reply.status in (401, 403):
                    raise Issue(ACCESS)
                if reply.status == 429:
                    seconds = reply.getheader('Retry-After', '')
                    return dict(status='error', code='check limit',
                                retry_after=routing.delay(seconds, 60))
                need(reply.status == 200, OFFLINE)
                raw = reply.read(LIMIT+1)
        need(len(raw) <= LIMIT, BAD)
        return json.loads(raw.decode('utf-8'), parse_float=Decimal)
    except (OSError, http.client.HTTPException):
        raise Issue(OFFLINE) from None
    except (ValueError, RecursionError):
        raise Issue(BAD) from None


def gateway(item, protocol, iso):
    need(item['status'] == 'active' and item['type'] in TYPES and protocol in ('socks5', 'http'), UNSUPPORTED)
    endpoint = item.get('socks' if protocol == 'socks5' else 'http')
    need(endpoint, UNSUPPORTED)
    addr = fmt.split_line(endpoint, fmt.LAYOUTS['plain'])
    network = {'ipv4shared': 'shared', 'ipv4': 'datacenter', 'ipv6': 'datacenter'}.get(item['type'], '')
    user, password = item.get('username') or '', item.get('password') or ''
    need(user and password or item.get('ip_auth') is True, UNSUPPORTED)
    return fmt.validate(dict(addr, protocol=protocol, country=iso, network=network,
                             login=user, password=password))


def catalog(doc):
    result = {}
    for p in items(doc):
        if p['type'] not in TYPES:
            continue
        key = identity(p)
        need(key not in result, BAD)
        cities = []
        if p['type'] == 'mobile':
            ops = {number(x['id']): text(x['name']) for x in p.get('operators') or []}
            for c in p.get('cities') or []:
                cities.append(dict(id=number(c['id']), operator=number(c['operator_id']),
                                   name=ops[c['operator_id']]+' · '+text(c['name']),
                                   available=number(c['available'], 0)))
        result[key] = dict(key=key, type=p['type'], country=p['country'],
                           iso=fmt.country(p.get('iso') or ''), available=number(p['available'], 0),
                           minimum=number(p['count_min']), maximum=number(p['count_max']),
                           periods=[number(n) for n in p['periods']], cities=cities)
    return result


def summarize(item, plans):
    plan = identity(item)
    kind, ident = item['type'], number(item['id'])
    ref = kind + ':' + str(ident)
    iso = plans.get(plan, {}).get('iso') or (item['country'] if item['country'] in fmt.COUNTRIES else '')
    need(item['status'] in ('expired', 'active'), BAD)
    valid = {}
    for protocol in ('socks5', 'http'):
        try:
            row = gateway(item, protocol, iso)
            valid[protocol] = fmt.bracket(row['address']) + ':' + str(row['port'])
        except (Issue, fmt.Invalid, ValueError):
            pass
    expire = text(item['expire'], 19)
    need(re.fullmatch(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d', expire), BAD)
    order = number(item['order_id']) if item.get('order_id') is not None else None
    binding = item.get('ip_auth_support')
    return dict(ref=ref, id=ident, order=order, type=kind, country=item['country'], iso=iso,
                plan=plan, active=item['status']=='active', expire=expire, gateways=valid,
                comment=text(item.get('comment') or '', 2048), renew=item.get('renew_support') is True,
                binding=binding if binding in ('order', 'proxy') else None,
                ip=text(item.get('ip_auth_addr') or '', 48), bound=item.get('ip_auth') is True)


class Orders:
    """Only the last intent per key fingerprint. Commit it before the paid request."""
    def __init__(self, account):
        self.account = account
        self.path = storage.xdg_root('XDG_DATA_HOME', '.local/share') / 'proxymania.sqlite3'

    @contextmanager
    def transaction(self):
        try:
            self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            self.path.touch(mode=0o600, exist_ok=True)
            with closing(sqlite3.connect(str(self.path), timeout=2)) as db, db:
                db.execute('CREATE TABLE IF NOT EXISTS orders (account TEXT PRIMARY KEY, payload TEXT NOT NULL)')
                db.execute('BEGIN IMMEDIATE')
                row = db.execute('SELECT payload FROM orders WHERE account=?', (self.account,)).fetchone()
                yield db, json.loads(row[0]) if row else None
        except (OSError, sqlite3.Error, ValueError):
            raise Issue(LOCAL) from None

    def read(self):
        with self.transaction() as (_, last):
            return last

    def save(self, data, previous):
        with self.transaction() as (db, last):
            need(last == previous, STALE)
            db.execute('INSERT OR REPLACE INTO orders VALUES (?,?)', (self.account, json.dumps(data)))


def blocked(last):
    return bool(last and last['state'] not in ('completed', 'failed', 'acknowledged'))


class AccountKey:
    """Profile-specific reference only. The key itself lives in Secret Service."""
    def __init__(self):
        self.path = storage.xdg_root('XDG_CONFIG_HOME', '.config') / 'proxymania-key.json'

    def slot(self):
        try:
            ref = json.loads(self.path.read_text(encoding='ascii'))
            if isinstance(ref, str) and re.fullmatch('[a-f0-9]{32}', ref):
                return ref
        except FileNotFoundError:
            return ''
        except (OSError, ValueError, RecursionError):
            pass
        return None  # Do not silently overwrite damaged metadata.

    @contextmanager
    def updating(self, message):
        try:
            self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            with self.path.with_suffix('.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                yield
        except OSError:
            raise Issue(message) from None

    @staticmethod
    def tool(action, ref, value=b''):
        return routing.secret_tool(action, 'proxymania', ref, 'XDrop ProxyMania', value)

    def store(self, key):
        with self.updating(SAVE_ERROR):
            need(self.slot() == '', SAVE_ERROR)
            ref = secrets.token_hex(16)
            try:
                self.tool('store', ref, key.encode('ascii'))
            except fmt.Invalid:
                raise Issue(SAVE_ERROR) from None
            try:
                routing.atomic(self.path, ref)
            except OSError:
                try:
                    self.tool('clear', ref)
                except fmt.Invalid:
                    raise Issue(ORPHAN) from None
                raise Issue(SAVE_ERROR) from None

    def lookup(self, ref):
        try:
            value = self.tool('lookup', ref).decode('ascii').rstrip('\n')
        except (fmt.Invalid, UnicodeError):
            raise Issue(routing.LOCKED) from None
        need(KEY_PATTERN.fullmatch(value), routing.LOCKED)
        need(self.slot() == ref, STALE)
        return value

    def forget(self, ref, local_only):
        with self.updating(CLEAR_ERROR):
            need(self.slot() == ref, STALE)
            if not local_only:
                try:
                    self.tool('clear', ref)
                except fmt.Invalid:
                    raise Issue(CLEAR_ERROR) from None
            self.path.unlink()


class Panel:
    def __init__(self, pool, send=request):
        self.pool, self.send = pool, send
        self.lock = threading.Lock()
        self.checked = deque()
        self.until = 0
        self.vault = AccountKey()
        self.auto_restore = True
        self.disconnect()

    def disconnect(self):
        self.key = self.revision = ''
        self.quote = self.orders = self.balance = self.balance_at = None
        self.plans, self.raw, self.rows = {}, {}, {}

    def limits(self):
        now = time.monotonic()
        while self.checked and self.checked[0] <= now - 60:
            self.checked.popleft()
        return dict(wait=max(0, math.ceil(self.until-now)),
                    checks=[math.ceil(t+60-now) for t in self.checked])

    def call(self, method, params=None, body=None):
        need(time.monotonic() >= self.until, WAIT)
        doc = self.send(self.key, method, params or {}, body)
        need(isinstance(doc, dict), BAD)
        if doc.get('status') == 'error':
            reason = doc.get('code')
            delay = doc.get('retry_after')
            if reason == 'check limit' or type(delay) is int:
                self.until = time.monotonic()+max(1, delay if type(delay) is int else 60)
            if method == 'get_order' and reason == 'order not found':
                raise NotFound(UNKNOWN)
            raise Issue(DENIED.get(reason, REFUSED))
        need(doc.get('status') == 'ok', BAD)
        return doc

    def read_balance(self):
        # A failed read must never leave a previous zero looking current.
        self.balance = self.balance_at = None
        self.balance = amount(self.call('get_balance')['balance']).copy_abs().quantize(Decimal('.01'))
        self.balance_at = int(time.time())
        return self.balance

    def refresh(self):
        self.quote = None
        self.read_balance()
        plans = catalog(self.call('get_catalog'))
        rows, raw = self.inventory(plans)
        self.rows, self.raw, self.plans = rows, raw, plans
        self.revision = secrets.token_hex(16)

    def inventory(self, plans):
        doc = self.call('get_proxies')
        proxies = items(doc)
        need(len(proxies) == number(doc['total'], 0), BAD)
        rows, raw = {}, {}
        for item in proxies:
            row = summarize(item, plans)
            need(row['ref'] not in rows, BAD)
            rows[row['ref']] = row
            raw[row['ref']] = item
        return rows, raw

    @staticmethod
    def key_revision(ref):
        return hashlib.sha256(ref.encode()).hexdigest() if ref else ''

    def state(self):
        ref = self.vault.slot()
        info = dict(keySaved=bool(ref), keyDamaged=ref is None, keyRevision=self.key_revision(ref),
                    keyring=ref is not None and bool(shutil.which('secret-tool')))
        if not self.key:
            return dict(info, connected=False)
        return dict(info, connected=True, revision=self.revision,
                    balance=str(self.balance) if self.balance is not None else None,
                    balanceAt=self.balance_at, **rates.snapshot(),
                    plans=list(self.plans.values()), rows=list(self.rows.values()),
                    order=self.orders.read(), poolRevision=self.pool.revision,
                    saved=bool(self.pool.saved), **self.limits())

    def select(self, data):
        refs = data.get('ids')
        need(isinstance(refs, list) and 1 <= len(refs) <= 1000 and
             all(isinstance(k, str) and k in self.rows for k in refs) and len(set(refs)) == len(refs))
        return [self.rows[k] for k in refs]

    def check(self, selected):
        need(len(selected) <= 10 and len({r['type'] for r in selected}) == 1, UNSUPPORTED)
        ids = ','.join(str(r['id']) for r in selected)
        # Count only dispatched checks, including attempts with a lost response.
        need(not self.limits()['wait'] and len(self.checked)+len(selected) <= 60, WAIT)
        self.checked.extend([time.monotonic()]*len(selected))
        doc = self.call('check_proxies', dict(type=selected[0]['type'], proxy_ids=ids))
        results = {number(row['id']): row for row in items(doc)}
        need(len(results) == len(doc['items']), BAD)
        updates = {}
        for row in selected:
            res = results.get(row['id'])
            if not res:
                updates[row['ref']] = None
                continue
            need(type(res['alive']) is bool, BAD)
            latency = res.get('time')
            need(latency is None or type(latency) in (int, Decimal) and 0 <= latency < 10**7, BAD)
            updates[row['ref']] = dict(alive=res['alive'], ip=str(ipaddress.ip_address(res['ip'])) if res.get('ip') else '',
                                ms=str(latency) if latency is not None else '',
                                reason=res.get('reason') if res.get('reason') in ('expired', 'not supported', 'no response') else '')

        for row in selected:
            row['check'] = updates[row['ref']]
        return updates

    def sync(self, data, rows):
        need(data.get('confirm') is True)
        protocol = data['protocol']
        records = {}
        for row in rows:
            need(protocol in row['gateways'], UNSUPPORTED)
            origin = self.orders.account + ':' + row['ref'] + ':' + protocol
            records[origin] = gateway(self.raw[row['ref']], protocol, row['iso'])
        self.pool.sync_provider(records, data.get('poolRevision'))
        return dict(self.state(), synced=len(records), cleanupWarning=self.pool.cleanup_warning)

    def changes(self, action, rows, data):
        need(len({r['type'] for r in rows}) == 1, UNSUPPORTED)
        args = dict(type=rows[0]['type'])
        body = {}
        if action == 'comment':
            args['comment'] = text(data['comment'])
        else:
            need(action == 'bind' and all(r['binding'] and r['active'] for r in rows), UNSUPPORTED)
            if any(r['binding']=='order' for r in rows):
                order = rows[0]['order']
                need(order and all(r['order']==order and r['binding']=='order' for r in rows), UNSUPPORTED)
                rows = [r for r in self.rows.values() if r['order']==order and r['active']]
                need(all(r['type']==args['type'] and r['binding']=='order' for r in rows), UNSUPPORTED)
            ip = data['ip']
            args['status'] = 'on' if ip else 'off'
            need(isinstance(ip, str))
            if ip:
                body['ip'] = fmt.address(str(ipaddress.ip_address(ip)))
        body['proxy_ids'] = [r['id'] for r in rows]
        return dict(action=action, args=args, body=body)

    def price(self, args, estimate_if_short=False):
        query = {key: args[key] for key in ('type', 'country', 'count', 'period')}
        doc = self.call('get_price', query)
        need(all(doc[k] == value for k, value in query.items()), BAD)
        total = amount(doc['sum']).quantize(Decimal('.01'))
        need(total > 0, BAD)
        balance = self.read_balance()
        if balance < total:
            need(estimate_if_short, FUNDS)
            return dict(total=str(total), balance=str(balance), shortfall=str(total-balance))
        return dict(total=str(total), balance=str(balance), left=str(balance-total))

    def prepare(self, data):
        self.quote = None
        action = data.get('action')
        need(action in ('buy','renew','comment','bind'))
        last = None
        rows = [] if action == 'buy' else self.select(data)
        if action in ('comment','bind'):
            preview = self.changes(action, rows, data)
        else:
            last = self.orders.read()
            need(not blocked(last), PENDING)
            key = data['plan'] if action=='buy' else rows[0]['plan']
            need(key in self.plans, UNSUPPORTED)
            plan = self.plans[key]
            count = number(data['count']) if action=='buy' else len(rows)
            period = number(data['period'])
            args = dict(type=plan['type'], country=plan['country'], count=count, period=period)
            body = None
            if action=='buy':
                need(plan['minimum'] <= count <= min(plan['maximum'],plan['available']))
                need(period in plan['periods'] and data['protocol'] in ('socks5','https'))
                args['protocol'] = data['protocol']
                if plan['cities']:
                    city = next((c for c in plan['cities'] if c['id']==data.get('city')), None)
                    need(city and city['available'] >= count)
                    args.update(operator_id=city['operator'], city_id=city['id'])
            else:
                need(all(r['plan']==key and r['renew'] for r in rows), UNSUPPORTED)
                need(period in ((30,90,360) if plan['type']=='mobile' else (30,60,90,180,360)))
                body = dict(proxy_ids=[r['id'] for r in rows])
            price = self.price(args, data.get('estimateIfShort') is True)
            preview = dict(action=action, args=args, body=body, **price)
            if 'shortfall' in price:
                # Read-only. No token, pending quote or journal entry.
                return dict(preview=preview, balanceAt=self.balance_at, **rates.snapshot())
        preview['token'] = secrets.token_hex(24)
        self.quote = (preview, time.monotonic()+90, last)
        return dict(preview=preview, balanceAt=self.balance_at, **rates.snapshot())

    def reconcile(self, last, doc):
        need(doc.get('kind') == last['kind'] and doc.get('request_id',last['request']) == last['request'], BAD)
        state = doc['state']
        need(state in ('completed','processing','partial','review','failed'), BAD)
        new = dict(last, state=state, order=number(doc['order_id']))
        if doc.get('sum') is not None and state in ('completed', 'partial'):
            new['charged'] = str(amount(doc['sum']))
        if last['kind']=='renew':
            new['renewed'] = [number(n) for n in doc.get('renewed') or []]
            new['failed'] = [number(f['id']) for f in doc.get('failed') or []]
            new['review'] = [number(n) for n in doc.get('review') or []]
            if new['review']:
                new['state'] = 'review'
        self.orders.save(new, last)
        return new

    def execute(self, data):
        need(self.quote and data.get('confirm') is True, STALE)
        plan, deadline, previous = self.quote
        need(data.get('token') == plan['token'] and time.monotonic() < deadline, STALE)
        self.quote = None
        action, args, body = plan['action'], plan['args'].copy(), plan['body']
        if action == 'bind':
            # Order-wide authorization must still cover exactly the reviewed inventory.
            current, _ = self.inventory(self.plans)
            previous_rows = {k: {f: v for f, v in r.items() if f != 'check'} for k, r in self.rows.items()}
            need(current == previous_rows and time.monotonic() < deadline, STALE)
        if action in ('comment','bind'):
            try:
                self.call('set_comment' if action=='comment' else 'set_ipauth', args, body)
                self.refresh()
            except (Issue, KeyError, ValueError, fmt.Invalid):
                self.revision = secrets.token_hex(16)
                raise Issue(CHANGED) from None
            return dict(self.state(), changed=True)
        need(self.orders.read() == previous, STALE)
        current = self.price(args)
        need(all(plan[k] == value for k,value in current.items()) and time.monotonic() < deadline, STALE)
        rid = 'xdrop-' + secrets.token_hex(16)
        last = dict(request=rid, kind=action, state='unknown', created=int(time.time()), total=plan['total'])
        args['request_id'] = rid
        if action=='renew':
            del args['count']
        self.orders.save(last, previous)
        self.balance = self.balance_at = None
        try:
            doc = self.call('buy_proxies' if action=='buy' else 'renew', args, body)
            self.reconcile(last, doc)
        except (Issue, ValueError, KeyError, TypeError, ArithmeticError):
            # A timeout or ambiguous error must never cause a second automatic payment.
            raise Issue(UNKNOWN) from None
        return dict(self.state(), submitted=True)

    def connect(self, key, remember=False):
        need(not self.key, STALE)
        need(type(remember) is bool)
        need(isinstance(key, str) and KEY_PATTERN.fullmatch(key), ACCESS)
        self.auto_restore = False
        self.key = key
        self.orders = Orders(hashlib.sha256(key.encode()).hexdigest())
        try:
            self.refresh()
            result = self.state()
            if remember:
                try:
                    self.vault.store(key)
                except Issue as exc:
                    return dict(result, keyWarning=str(exc))
                return self.state()
            return result
        except Exception:
            self.disconnect()
            raise

    def action(self, data):
        op = data.get('op')
        if op == 'state':
            return self.state()
        if op == 'open':
            # No Secret Service prompt or provider traffic on application startup.
            if not self.key and self.auto_restore:
                self.auto_restore = False
                ref = self.vault.slot()
                if ref:
                    return self.connect(self.vault.lookup(ref))
            return self.state()
        if op == 'connect':
            return self.connect(data.get('key'), data.get('remember', False))
        if op in ('resume', 'forget', 'unlink'):
            ref = self.vault.slot()
            need(ref and data.get('keyRevision') == self.key_revision(ref), STALE)
            if op == 'resume':
                need(not self.key, STALE)
                return self.connect(self.vault.lookup(ref))
            need(data.get('confirm') is True and (data.get('revision') or '') == self.revision, STALE)
            self.vault.forget(ref, op == 'unlink')
            self.disconnect()
            self.auto_restore = False
            return self.state()
        need(self.key and data.get('revision') == self.revision, STALE)
        if op == 'disconnect':
            self.disconnect()
        elif op == 'refresh':
            self.refresh()
        elif op == 'balance':
            value = self.read_balance()
            return dict(balance=str(value), balanceAt=self.balance_at, **rates.snapshot(), **self.limits())
        elif op == 'rate':
            need(data.get('confirm') is True)
            try:
                rates.update(data.get('currency'), data.get('source'), data.get('value'))
                return rates.snapshot()
            except rates.RateError as exc:
                raise Issue(str(exc)) from None
        elif op == 'check':
            updates = self.check(self.select(data))
            if data.get('delta') is True:
                return dict(revision=self.revision, updates=updates, **self.limits())
        elif op == 'sync':
            return self.sync(data, self.select(data))
        elif op == 'prepare':
            return self.prepare(data)
        elif op == 'execute':
            return self.execute(data)
        elif op in ('lookup','acknowledge'):
            last = self.orders.read()
            need(last and last['request'] == data.get('request'), STALE)
            if op == 'lookup':
                try:
                    doc = self.call('get_order', dict(request_id=last['request']))
                except NotFound:
                    need(last['state'] in ('unknown', 'missing'), UNKNOWN)
                    self.orders.save(dict(last, state='missing'), last)
                else:
                    self.reconcile(last, doc)
            else:
                need(data.get('confirm') is True and last['state'] in ('partial','missing'), PENDING)
                self.orders.save(dict(last, state='acknowledged'), last)
        else:
            raise Issue(INVALID)
        return self.state()

    def command(self, data, stopping=None):
        need(self.lock.acquire(False), BUSY)
        try:
            need(not stopping or not stopping(), BUSY)
            return self.action(data)
        except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError, RecursionError):
            raise Issue(BAD) from None
        except OSError:
            raise Issue(LOCAL) from None
        finally:
            self.lock.release()
