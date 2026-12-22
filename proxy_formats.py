"""Strict, non-executable interchange formats for the local proxy pool."""
import csv
import io
import ipaddress
import re
import socket
import uuid
from urllib import parse

PROTOCOLS = ('socks5', 'http', 'https', 'vless')
NETWORKS = ('', 'shared', 'datacenter', '4G', '5G')
COLUMNS = 'address port login password protocol country network profile'.split()
COUNTRIES = set(("AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW").split())
LIMIT = 5000
TOO_MANY = 'Максимум 5000 прокси.'
INVALID = 'Проверьте формат, адрес и порт прокси.'
LAYOUTS = {'standard': '{ip}:{port}:{login}:{pass}', 'address': '{ip}:{port}@{login}:{pass}',
           'credentials': '{login}:{pass}@{ip}:{port}', 'plain': '{ip}:{port}'}


class Invalid(Exception):
    """Only safe, local strings are used in errors."""


def require(condition):
    if not condition:
        raise Invalid(INVALID)


def clean(value, size=255):
    require(isinstance(value, str) and len(value.encode('utf-8')) <= size and
            not re.search(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]', value))
    return value


def address(value):
    clean(value)
    require(value and '%' not in value)
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        name = value.lower()
        require(len(name) <= 253 and '.' in name and re.fullmatch('[a-z]{2,63}', name.split('.')[-1])
                and not name.endswith(('.local', '.internal', '.localhost', '.home', '.lan'))
                and all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', x)
                        for x in name.split('.')))
        return name
    require(ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_link_local
            or ip.is_unspecified or ip.is_loopback or getattr(ip, 'ipv4_mapped', None)
            or getattr(ip, 'is_site_local', False) or getattr(ip, 'sixtofour', None)
            or getattr(ip, 'teredo', None)))
    return str(ip)


def resolve(host):
    """Validate every DNS result, then pin one numerical gateway for this connection."""
    host = address(host)
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        ips = [address(x[4][0]) for x in socket.getaddrinfo(host, 0, type=socket.SOCK_STREAM)]
        require(ips)
        return ips[0]


def bracket(host):
    return '[' + host + ']' if ':' in host else host


def country(value):
    value = clean(value, 2).upper()
    require(not value or value in COUNTRIES)
    return value


def profile(uri):
    """Supported Xray subset: VLESS with authenticated TLS over TCP or WebSocket."""
    clean(uri, 4096)
    require(uri.startswith('vless://') and not re.search(r'\s|\\|%(?![\da-fA-F]{2})', uri))
    u = parse.urlsplit(uri)
    require(u.username and str(uuid.UUID(u.username)) == u.username.lower() and
            u.password is None and u.netloc.count('@') == 1 and u.hostname and u.port and u.path in ('', '/'))
    host = address(u.hostname)
    fields = parse.parse_qsl(u.query, strict_parsing=True, keep_blank_values=True, max_num_fields=12)
    opts = dict(fields)
    require(len(fields) == len(opts) and opts.keys() <= {'security', 'type', 'encryption', 'sni', 'host', 'path', 'flow'})
    require(opts.get('security') == 'tls' and opts.get('encryption', 'none') == 'none')
    kind = opts.get('type', 'tcp')
    require(kind in ('tcp', 'ws'))
    stream = dict(network=kind, security='tls', tlsSettings=dict(serverName=address(opts.get('sni', host))))
    flow = opts.get('flow', '')
    require(flow in ('', 'xtls-rprx-vision'))
    if kind == 'ws':
        path = clean(opts.get('path', '/'), 512)
        require(not flow and path.startswith('/') and not path.startswith('//') and '\\' not in path)
        stream['wsSettings'] = dict(path=path, host=address(opts.get('host', host)))
    else:
        require('path' not in opts and 'host' not in opts)
    return dict(address=host, port=u.port, id=u.username, flow=flow, encryption='none'), stream


def validate(record):
    r = {key: record.get(key, '') for key in COLUMNS}
    r['country'] = country(r['country'])
    require(r['protocol'] in PROTOCOLS and r['network'] in NETWORKS)
    if r['protocol'] == 'vless':
        require(not r['login'] and not r['password'])
        server, _ = profile(r['profile'])
        require((not r['address'] or r['address'] == server['address']) and
                (not r['port'] or str(r['port']) == str(server['port'])))
        r.update(address=server['address'], port=server['port'])
    else:
        require(not r['profile'])
        r['address'] = address(r['address'])
        require(re.fullmatch(r'[0-9]{1,5}', str(r['port'])) and 1 <= int(r['port']) <= 65535)
        r['port'] = int(r['port'])
        user, pw = clean(r['login']), clean(r['password'])
        require(':' not in user and bool(user) == bool(pw))
    return r


def layout(data):
    key = data.get('format', 'standard')
    require(isinstance(key, str))
    if key != 'custom':
        require(key in LAYOUTS)
        return LAYOUTS[key]
    template = clean(data.get('custom'), 100)
    tokens = re.findall(r'\{[a-z]+\}', template)
    require(sorted(tokens) in (sorted(['{ip}', '{port}']), sorted(['{ip}', '{port}', '{login}', '{pass}'])))
    require('}{' not in template and re.fullmatch(r'[-:| @,;/.=_+]*', re.sub(r'\{[a-z]+\}', '', template)))
    return template


def split_line(line, pattern):
    # Split on literal delimiters only. Brackets keep IPv6 colons out of the grammar.
    rest, result = line, {}
    parts = re.split(r'\{(ip|port|login|pass)\}', pattern)
    require(rest.startswith(parts[0]))
    rest = rest[len(parts[0]):]
    for i in range(1, len(parts), 2):
        key, sep = parts[i:i+2]
        bracketed = key == 'ip' and rest.startswith('[')
        if bracketed:
            end = rest.index(']')
            value = rest[1:end]
            require(':' in value and rest[end+1:].startswith(sep))
            rest = rest[end+1+len(sep):]
        elif i == len(parts)-2:
            require(rest.endswith(sep))
            value, rest = rest[:len(rest)-len(sep)], ''
        else:
            value, found, rest = rest.partition(sep)
            require(found)
        require(value and (key != 'ip' or ':' not in value or bracketed))
        result[{'ip': 'address', 'pass': 'password'}.get(key, key)] = value
    require(not rest)
    return result


def line(r, pattern=None):
    if r['profile']:
        return r['profile']
    if pattern is None:
        pattern = LAYOUTS['standard' if r['login'] else 'plain']
    if '{login}' in pattern and not r['login']:
        if pattern == LAYOUTS['standard']:
            pattern = LAYOUTS['plain']
        else:
            raise Invalid('Для этих данных выберите CSV.')
    fields = {'ip': bracket(r['address']), 'port': str(r['port']), 'login': r['login'], 'pass': r['password']}
    result = re.sub(r'\{(ip|port|login|pass)\}', lambda m: fields[m[1]], pattern)
    try:
        require(all(str(r[k]) == v for k, v in split_line(result, pattern).items()))
    except (Invalid, ValueError):
        raise Invalid('Для этих данных выберите CSV.') from None
    return result


def protect(value):
    s = str(value)
    return "'" + s if s.startswith("'") or s.lstrip().startswith(('=', '-', '+', '@', "'")) else s


def unprotect(s):
    return s[1:] if s.startswith("'") and protect(s[1:]) == s else s


def export(rows, data):
    if data.get('file') == 'csv':
        output = io.StringIO(newline='')
        writer = csv.writer(output, quoting=csv.QUOTE_ALL)
        writer.writerow(COLUMNS)
        for row in rows:
            writer.writerow([protect(row[k]) for k in COLUMNS])
        return output.getvalue()
    pattern = layout(data)
    if any(r['login'] and '{login}' not in pattern for r in rows):
        require(data.get('omit') is True)
    if any(r['profile'] for r in rows) and any(not r['profile'] for r in rows):
        raise Invalid('Для этих данных выберите CSV.')
    return ''.join(line(r, pattern) + '\n' for r in rows)


def parse_rows(data):
    raw = data.get('text')
    require(isinstance(raw, str) and len(raw.encode('utf-8')) <= 1024*1024)
    raw = raw.lstrip('\ufeff')
    defaults = {k: data.get(k, '') for k in ('country', 'network')}
    defaults['protocol'] = data.get('protocol', 'socks5')
    records, errors = [], []
    if data.get('file') == 'csv':
        reader = csv.reader(io.StringIO(raw, newline=''), strict=True)
        names = [v.strip().lower() for v in next(reader, [])]
        require(names and len(set(names)) == len(names) and set(names) <= set(COLUMNS)
                and ({'address', 'port'} <= set(names) or 'profile' in names))
        source = ((reader.line_num, row) for row in reader if row)
    else:
        pattern = layout(data)
        source = ((n, row) for n, row in enumerate(re.split(r'\r\n?|\n', raw), 1) if row.strip())
    for n, row in source:
        if len(records) + len(errors) >= LIMIT:
            raise Invalid(TOO_MANY)
        try:
            if isinstance(row, list):
                require(len(row) == len(names))
                fields = dict(zip(names, map(unprotect, row)))
                if fields.get('profile') and not fields.get('protocol'):
                    fields['protocol'] = 'vless'
            elif row.startswith('vless://'):
                fields = dict(protocol='vless', profile=row)
            else:
                plain = re.fullmatch(r'(?:\[[a-fA-F0-9:]+\]|[^:]+):[0-9]{1,5}', row)
                default_plain = pattern == LAYOUTS['standard'] and plain
                fields = split_line(row, LAYOUTS['plain'] if default_plain else pattern)
            records.append((n, validate({**defaults, **fields})))
        except (Invalid, ValueError, UnicodeError, TypeError):
            errors.append(n)
    require(records or errors)
    return records, errors
