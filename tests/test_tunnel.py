"""Loopback TLS fixtures for CONNECT, HTTPS proxy and authenticated SOCKS5."""
import base64
import contextlib
import json
import os
from pathlib import Path
import shutil
import socket
import socketserver
import ssl
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import media
import proxy_formats as fmt
import proxy_net
import routing


class Origin(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            with self.server.tls.wrap_socket(self.connection, server_side=True) as tls:
                with tls.makefile('rb') as r:
                    first = r.readline()
                    while r.readline().strip():
                        pass
                meta = first.startswith(b'GET /2/status/123456 ')
                url = 'https://video.twimg.com/tweet_video/demo.mp4'
                body = json.dumps({'status':{'id':'123456','media':{'all':[
                    {'type':'gif','url':url}]}}}).encode() if meta else self.server.sample
                mime = 'application/json' if meta else 'video/mp4'
                head = 'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Type: {}\r\nContent-Length: {}\r\n\r\n'
                tls.sendall(head.format(mime,len(body)).encode()+body)
        except (ssl.SSLError, ConnectionError):
            pass


class Gateway(socketserver.BaseRequestHandler):
    def handle(self):
        conn = self.request
        conn.settimeout(4)
        if self.server.kind == 'https':
            conn = self.server.tls.wrap_socket(conn, server_side=True)
        with conn, conn.makefile('rb', buffering=0) as f:
            if self.server.kind == 'socks5':
                def size():
                    return f.read(1)[0]
                assert size() == 5 and 2 in f.read(size())
                conn.sendall(bytes([5,2]))
                assert size() == 1
                login, pw = f.read(size()), f.read(size())
                if (login,pw) != (b'fixture',b'demo:only'):
                    conn.sendall(bytes([1,1]))
                    return
                conn.sendall(bytes([1,0]))
                assert f.read(4) == bytes([5,1,0,3])
                host = f.read(size()).decode('ascii')
                assert f.read(2) == bytes([1,187])
                ack = bytes([5,0,0,1,127,0,0,1,1,187])
            else:
                first = f.readline()
                headers = []
                while True:
                    line = f.readline().strip()
                    if not line:
                        break
                    headers.append(line)
                if first.startswith(b'OPTIONS'):
                    conn.sendall(b'HTTP/1.1 407 Proxy Authentication Required\r\n\r\n')
                    return
                assert first.startswith(b'CONNECT ')
                host = first.split()[1].decode().split(':')[0]
                expected = base64.b64encode(b'fixture:demo:only')
                assert b'Proxy-Authorization: Basic '+expected in headers
                ack = b'HTTP/1.1 200 Connection established\r\n\r\n'
            assert host in ('api.fxtwitter.com','video.twimg.com')
            self.server.calls.append(host)
            conn.sendall(ack)
            with socket.create_connection(self.server.target,timeout=4) as upstream:
                def pipe(a,b):
                    try:
                        while True:
                            chunk = a.recv(65536)
                            if not chunk:
                                break
                            b.sendall(chunk)
                    except OSError:
                        pass
                    with contextlib.suppress(OSError):
                        b.shutdown(socket.SHUT_WR)
                relay = threading.Thread(target=pipe,args=(upstream,conn),daemon=True)
                relay.start()
                pipe(conn,upstream)
                relay.join(5)


class IPv6(socketserver.ThreadingTCPServer):
    address_family = socket.AF_INET6


@unittest.skipUnless(shutil.which('curl') and shutil.which('openssl'), 'requires curl and OpenSSL')
class TunnelTests(unittest.TestCase):
    def exercise(self, kind, v6=False):
        with tempfile.TemporaryDirectory() as td, contextlib.ExitStack() as stack:
            root = Path(td)
            pem,key = root/'cert.pem',root/'key.pem'
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                            '-subj','/CN=api.fxtwitter.com','-addext',
                            'subjectAltName=DNS:api.fxtwitter.com,DNS:video.twimg.com,IP:127.0.0.1',
                            '-keyout',str(key),'-out',str(pem)],check=True,stderr=subprocess.DEVNULL)
            origin = stack.enter_context(socketserver.ThreadingTCPServer(('127.0.0.1',0), Origin))
            try:
                proxy = IPv6(('::1',0), Gateway) if v6 else socketserver.ThreadingTCPServer(('127.0.0.1',0), Gateway)
            except OSError:
                if v6:
                    self.skipTest('IPv6 loopback unavailable')
                raise
            stack.enter_context(proxy)
            origin.tls = proxy.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            origin.tls.load_cert_chain(pem,key)
            origin.sample = b'\0\0\0\x18ftypisom' + b'\0'*400
            if shutil.which('ffmpeg'):
                subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','color=c=teal:s=64x64:d=0.4',
                                '-c:v','mpeg4',str(root/'demo.mp4')],check=True)
                origin.sample = (root/'demo.mp4').read_bytes()
            proxy.kind,proxy.calls,proxy.target = kind,[],origin.server_address
            for srv in [origin,proxy]:
                threading.Thread(target=srv.serve_forever,args=(.01,),daemon=True).start()
                stack.callback(srv.shutdown)
            stack.enter_context(patch.dict(os.environ,XDG_CONFIG_HOME=td,XDG_DATA_HOME=td,
                                          CURL_CA_BUNDLE=str(pem),NO_PROXY='*'))
            # Only synthetic fixtures can direct these tests to loopback.
            stack.enter_context(patch.object(fmt,'resolve',return_value=proxy.server_address[0]))
            original = proxy_net.gateway
            def fixture(row,ip):
                return original(row,ip)+proxy_net.config('proxy-cacert',str(pem))
            stack.enter_context(patch.object(proxy_net,'gateway',side_effect=fixture))
            row = dict(address=proxy.server_address[0],port=proxy.server_address[1],
                       protocol=kind,login='fixture',password='demo:only')
            target = 'https://api.fxtwitter.com/2/status/123456'
            if kind=='socks5' and not v6:
                with self.assertRaises(fmt.Invalid):
                    proxy_net.Stream(dict(row,password='wrong'),target,{},4)
                self.assertFalse(proxy.calls)
                with patch.dict(os.environ,CURL_CA_BUNDLE=''):
                    with self.assertRaisesRegex(fmt.Invalid,proxy_net.TLS):
                        proxy_net.Stream(row,target,{},4)
                proxy.calls.clear()
            pool = routing.Pool()
            pool.rows['test'] = row
            pool.mode = 'round'
            with patch.object(media.request,'build_opener',side_effect=AssertionError('direct fallback')):
                post = media.routed_lookup('https://x.com/Example/status/123456',pool)
                job = media.Transfer()
                job.run(root,post,0,0)
                self.assertEqual(job.status['stage'],'done',job.status)
                self.assertEqual((root/job.status['filename']).read_bytes(),origin.sample)
            self.assertEqual(proxy.calls,['api.fxtwitter.com','video.twimg.com'])

    def test_socks5_ipv4(self):
        self.exercise('socks5')

    def test_socks5_ipv6(self):
        self.exercise('socks5',True)

    def test_http_connect(self):
        self.exercise('http')

    def test_https_to_proxy(self):
        self.exercise('https')
