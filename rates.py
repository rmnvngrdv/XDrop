"""Optional, dated display rates. No account data or payment calculations."""
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
import http.client
import json
import re
from xml.etree import ElementTree as ET

import routing
import storage

CODES = ('USD', 'CNY')
LIMIT = 128 * 1024
UNAVAILABLE = 'Не удалось получить курс Банка России. Введите курс вручную или повторите позже.'
INVALID = 'Введите курс от 0,1 до 10 000 ₽ с точностью до шести знаков.'
SAVE = 'Не удалось сохранить курс. Проверьте права на папку настроек.'


class RateError(ValueError):
    pass


def parse_rate(value):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,5}([.,][0-9]{1,6})?', value):
        n = Decimal(value.replace(',', '.'))
        if Decimal('0.1') <= n <= 10000:
            return format(n.normalize(), 'f')
    raise RateError(INVALID)


def valid_day(day):
    # A Friday release may carry the following day's effective date.
    return -2 <= (date.today() - day).days <= 7


def daily():
    """Only on user request. A fixed URL, no redirects, retries or account headers."""
    try:
        with closing(http.client.HTTPSConnection('www.cbr.ru', timeout=8)) as conn:
            conn.request('GET', '/scripts/XML_daily.asp')
            with conn.getresponse() as reply:
                if reply.status != 200:
                    raise ValueError
                raw = reply.read(LIMIT+1)
        if len(raw) > LIMIT or b'<!' in raw or b'\x00' in raw:
            raise ValueError
        root = ET.fromstring(raw.decode('cp1251'))
        day = datetime.strptime(root.attrib['Date'], '%d.%m.%Y').date()
        if root.tag != 'ValCurs' or not valid_day(day):
            raise ValueError
        result = {}
        for row in root.findall('Valute'):
            code = row.findtext('CharCode')
            if code not in CODES:
                continue
            nominal = row.findtext('Nominal')
            value = row.findtext('Value')
            if (code in result or nominal not in ('1', '10', '100', '1000', '10000')
                    or not re.fullmatch(r'[0-9]{1,9}([.,][0-9]{1,8})?', value or '')):
                raise ValueError
            unit = Decimal(value.replace(',', '.')) / int(nominal)
            rub = parse_rate(format(unit, '.6f'))
            result[code] = dict(rub=rub, date=day.isoformat(), source='cbr')
        if len(result) != len(CODES):
            raise ValueError
        return result
    except (OSError, http.client.HTTPException, ValueError, ET.ParseError, KeyError, OverflowError):
        raise RateError(UNAVAILABLE) from None


def path():
    return storage.xdg_root('XDG_CONFIG_HOME', '.config') / 'display-rates.json'


def _valid(row):
    try:
        day = date.fromisoformat(row['date'])
        if valid_day(day) and row['source'] in ('cbr', 'manual'):
            return dict(rub=parse_rate(row['rub']), date=day.isoformat(), source=row['source'])
    except (KeyError, TypeError, ValueError):
        pass
    return None


def snapshot():
    """Read both sources in one pass. Older versions only see the active rates."""
    active, other = {}, {}
    try:
        with path().open('rb') as f:
            raw = f.read(2049)
        data = json.loads(raw) if len(raw) <= 2048 else None
    except (OSError, ValueError, RecursionError):
        data = None
    if isinstance(data, dict):
        saved = data.get('alternates')
        for code in CODES:
            row = _valid(data.get(code))
            alt = _valid(saved.get(code)) if isinstance(saved, dict) else None
            if row:
                active[code] = row
            if alt and (not row or row['source'] != alt['source']):
                other[code] = alt
    return dict(rates=active, alternates=other)


def read():
    return snapshot()['rates']


def update(code, source, value):
    if code not in CODES or source not in ('manual', 'cbr', 'clear', 'saved'):
        raise RateError(INVALID)
    # Fetch first so a failed request cannot invalidate a working local rate.
    bank = daily() if source == 'cbr' else {}
    state = snapshot()
    data, other = state['rates'], state['alternates']

    def select(name, row):
        previous = data.get(name)
        if other.get(name, {}).get('source') == row['source']:
            other.pop(name)
        if previous and previous['source'] != row['source']:
            other[name] = previous
        data[name] = row

    if source == 'cbr':
        for name, row in bank.items():
            if name != code and data.get(name, {}).get('source') == 'manual':
                other[name] = row
            else:
                select(name, row)
    elif source == 'manual':
        select(code, dict(rub=parse_rate(value), date=date.today().isoformat(), source=source))
    elif source == 'saved':
        if code not in other or other[code]['source'] != value:
            raise RateError('Этот курс уже недоступен. Откройте окно заново.')
        select(code, other[code])
    else:
        data.pop(code, None)
        other.pop(code, None)
    payload = dict(data, alternates=other) if other else data
    try:
        routing.atomic(path(), payload)
    except OSError:
        raise RateError(SAVE) from None
    return data
