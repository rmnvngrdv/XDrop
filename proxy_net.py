"""One-shot streaming HTTPS transport. No credentials in argv, files or diagnostics."""
import contextlib
import http.client
import io
import json
import os
import select
import re
import secrets
import shutil
import socket
import subprocess
import time
from urllib.error import HTTPError

import proxy_formats as fmt

MISSING = 'Для VLESS установите Xray-core и проверьте профиль TLS.'
FAILED = 'Прокси недоступен. Проверьте адрес, протокол и доступ.'
TLS = 'Не удалось проверить сертификат TLS.'
CURL = 'Для подключения через прокси установите curl.'


def finish(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(1)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    for f in (process.stdin, process.stdout):
        if f:
            with contextlib.suppress(OSError):
                f.close()


@contextlib.contextmanager
def xray(row, ip):
    binary = shutil.which('xray')
    if not binary:
        raise fmt.Invalid(MISSING)
    server, stream = fmt.profile(row['profile'])
    server['address'] = ip
    user = dict(user='xdrop')
    user['pass'] = secrets.token_hex(24)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    inbound = dict(listen='127.0.0.1', port=port, protocol='socks',
                   settings=dict(auth='password', accounts=[user], udp=False))
    outbound = dict(protocol='vless', settings=server, streamSettings=stream)
    config = dict(log=dict(loglevel='none'), inbounds=[inbound], outbounds=[outbound])
    proc = subprocess.Popen([binary, 'run', '-format', 'json', '-c', 'stdin:'],
                            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        try:
            proc.stdin.write(json.dumps(config).encode())
            proc.stdin.close()
        except BrokenPipeError:
            # Early exit may surface on write, on flush, or via poll below.
            raise fmt.Invalid(MISSING) from None
        for _ in range(60):
            if proc.poll() is not None:
                raise fmt.Invalid(MISSING)
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=.1):
                    break
            except OSError:
                time.sleep(.05)
        else:
            raise fmt.Invalid(MISSING)
        yield dict(protocol='socks5', address='127.0.0.1', port=port,
                   login=user['user'], password=user['pass'])
    finally:
        finish(proc)


def config(key, value):
    if re.search(r'[\x00-\x1f\x7f]', value):
        raise fmt.Invalid(FAILED)
    return key + ' = "' + value.replace('\\', '\\\\').replace('"', '\\"') + '"\n'


def gateway(row, ip):
    proto = row['protocol']
    host, port = fmt.bracket(ip), row['port']
    text = ''
    # SOCKS negotiates its authentication method and HTTPS verifies the gateway
    # certificate before credentials are sent. Probe plain HTTP without credentials.
    if proto == 'http' and row['login']:
        with socket.create_connection((ip, port), timeout=5) as conn:
            conn.sendall(b'OPTIONS * HTTP/1.1\r\nHost: proxy\r\nConnection: close\r\n\r\n')
            with conn.makefile('rb') as reply:
                if not re.match(rb'HTTP/1\.[01] [1-5]\d\d ', reply.readline(1024)):
                    raise fmt.Invalid(FAILED)
    if proto == 'https' and row['address'] != ip:
        text += config('resolve', '{}:{}:{}'.format(row['address'], port, host))
        host = row['address']
    scheme = 'socks5h' if proto == 'socks5' else proto
    text += config('proxy', '{}://{}:{}'.format(scheme, host, port))
    if row['login']:
        text += config('proxy-user', row['login'] + ':' + row['password'])
    return text


class CurlReader(io.RawIOBase):
    """Wait for curl in short slices so cancellation also interrupts a stalled read."""
    def __init__(self, pipe, stop):
        self.fd = pipe.fileno()
        self.stop = stop

    def readable(self):
        return True

    def readinto(self, buffer):
        poller = select.poll()
        poller.register(self.fd, select.POLLIN)
        while not self.stop.is_set():
            if poller.poll(150):
                return os.readv(self.fd, [buffer])
        raise InterruptedError()


class Stream:
    def __init__(self, row, url, headers, timeout, probe=False, stop=None):
        self.stack = contextlib.ExitStack()
        try:
            if not shutil.which('curl'):
                raise fmt.Invalid(CURL)
            ip = fmt.resolve(row['address'])
            if row['protocol'] == 'vless':
                row = self.stack.enter_context(xray(row, ip))
                ip = row['address']
            body = gateway(row, ip) + config('url', url)
            for name, value in headers.items():
                body += config('header', name + ': ' + value)
            cmd = ['curl', '--disable', '--silent', '--config', '-', '--noproxy', '',
                   '--proto', '=https', '--globoff', '--http1.1', '--suppress-connect-headers',
                   '--include', '--no-buffer', '--connect-timeout', str(timeout),
                   '--speed-limit', '1', '--speed-time', str(timeout),
                   '--max-time', str(15 if probe else (timeout if timeout <= 12 else 7200))]
            if probe:
                cmd.append('--head')
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL)
            self.stack.callback(finish, self.proc)
            self.proc.stdin.write(body.encode('utf-8'))
            self.proc.stdin.close()
            self.reader = self.proc.stdout
            if stop is not None:
                self.reader = self.stack.enter_context(io.BufferedReader(CurlReader(self.proc.stdout, stop)))
            for _ in range(6):
                status = self.reader.readline(4096)
                if not status:
                    self.check()
                match = re.match(rb'^HTTP/1\.[01] (\d{3})\b', status)
                if not match:
                    raise fmt.Invalid(FAILED)
                self.status = int(match[1])
                self.headers = http.client.parse_headers(self.reader)
                if self.status >= 200:
                    break
            if not 200 <= self.status < 300:
                raise HTTPError(url, self.status, 'HTTP', self.headers, None)
        except BaseException:
            self.close()
            raise

    def check(self):
        rc = self.proc.wait()
        if rc in (51, 60, 77, 83, 90, 91):
            raise fmt.Invalid(TLS)
        if rc:
            raise fmt.Invalid(FAILED)

    def read(self, size=-1):
        block = self.reader.read(size)
        if not block or size < 0:
            try:
                self.check()
            except fmt.Invalid:
                raise OSError(FAILED) from None
        return block

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.stack.close()
