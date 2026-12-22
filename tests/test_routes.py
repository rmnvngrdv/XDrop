"""Offline proxy and privacy regression tests. No provider traffic or real accounts."""
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, Mock
from urllib.error import HTTPError

import app
from batch import Batch
import media
import proxy_formats as fmt
import proxy_net
import routing
from test_batch import LINK, fake_doc, source

V6 = '2606:4700:4700::1111'
VLESS = 'vless://11111111-2222-4333-8444-555555555555@a.example.org:443?security=tls&type=ws&path=%2Fpath#demo'
DEMO = 'a.example.org:1080:fixture:demo:only'


class Formats(unittest.TestCase):
    def parsed(self, raw, **opts):
        records, errors = fmt.parse_rows(dict(text=raw, **opts))
        self.assertFalse(errors)
        return [r for _, r in records]

    def test_txt(self):
        for key, raw in [('standard', DEMO), ('address', 'a.example.org:1080@sample:demo:only'),
                         ('credentials', 'fixture:demo:only@a.example.org:1080'),
                         ('plain', 'a.example.org:1080'), ('custom', 'sample|demo:only|a.example.org|1080')]:
            opts = dict(format=key, custom='{login}|{pass}|{ip}|{port}')
            records = self.parsed('\ufeff'+raw+'\r\n', **opts)
            self.assertEqual(fmt.export(records, opts), raw+'\n')

    def test_ipv6_compression_and_vless(self):
        rows = self.parsed('[2606:4700:4700:0:0:0:0:1111]:80:x:y\n'+VLESS, network='4G')
        self.assertEqual(rows[0]['address'], V6)
        self.assertEqual(fmt.line(rows[0]), '['+V6+']:80:x:y')
        self.assertEqual(fmt.line(rows[1]), VLESS)
        with patch.object(proxy_net.shutil, 'which', return_value=None):
            with self.assertRaises(fmt.Invalid):
                with proxy_net.xray(rows[1], V6):
                    self.fail()

    def test_strict_rules(self):
        bad = ['localhost:55', '192.168.1.1:8080', '127.1:8080', '192.0.2.1:8080',
               '[::1]:80', '[fe80::2%eth0]:8080', '[::ffff:7f00:1]:80', V6+':8080',
               'a.example.org:0','a.example.org:65536','a.example.org:8888:bad:\0',
               '0x7f000001:80','[ff02::1]:80', VLESS.replace('tls','none'),
               VLESS.replace('#', '&config=/tmp/no#'), VLESS.replace('ws','invalid')]
        self.assertEqual(fmt.parse_rows(dict(text='\n'.join(bad),format='plain'))[1],
                         list(range(1,len(bad)+1)))
        with self.assertRaises(fmt.Invalid):
            fmt.layout(dict(format='custom',custom='{ip}:{port}{login.__class__}'))
        with patch.object(fmt.socket,'getaddrinfo',return_value=[(0,0,0,0,('127.0.0.1',0))]):
            self.assertRaises(fmt.Invalid,fmt.resolve,'a.example.org')

    def test_csv_quotes_and_formula_protection(self):
        rows = self.parsed(DEMO,network='5G',country='vn')+self.parsed(VLESS,country='nl')
        rows += self.parsed('['+V6+']:1080:a:b', country='no')
        for s in ['=2+2', "'test", " +SUM()", 'a,b"c', '@note', '-5']:
            rows[0]['password'] = s
            raw = fmt.export(rows,dict(file='csv'))
            self.assertNotIn('"=2+2"',raw)
            self.assertEqual(rows,self.parsed(raw,file='csv'))
        with self.assertRaises(fmt.Invalid):
            rows[0]['password']='demo@host'
            fmt.export(rows,dict(format='credentials'))


class PoolTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path = Path(td.name)
        env = patch.dict(os.environ,XDG_CONFIG_HOME=td.name,XDG_DATA_HOME=td.name)
        env.start()
        self.addCleanup(env.stop)
        self.pool = routing.Pool()

    def act(self, op, **options):
        return self.pool.command(dict(revision=self.pool.revision,op=op,**options))

    def test_preview_is_atomic_and_masked(self):
        sample = DEMO+'\n'+DEMO+'\n'+VLESS
        data = self.act('preview',text=sample)
        self.assertEqual(data['duplicates'],[2])
        result = self.act('import',text=sample)
        self.assertEqual(len(result['rows']),2)
        for secret in ['demo:only','fixture','11111111-2222']:
            self.assertNotIn(secret,json.dumps([data,result]))
            self.assertNotIn(secret,self.pool.path.read_text())
        self.assertEqual(self.pool.path.stat().st_mode & 0o777,0o600)
        self.assertRaises(fmt.Invalid,self.act,'import',text=DEMO+'\nbad')
        self.assertEqual(self.act('list'),result)
        self.assertEqual(self.act('copy',id=result['rows'][0]['id'])['value'],DEMO)
        self.assertRaises(fmt.Invalid,self.act,'delete',ids=list(self.pool.rows))
        self.assertRaises(fmt.Invalid,self.pool.command,dict(op='export',revision='old'))

    def test_merge_replace_and_no_silent_fallback(self):
        self.act('import',country='NL',text=DEMO)
        self.act('import',country='VN',text=DEMO.replace('a.', 'b.'))
        self.act('import',method='add',text=DEMO+'1')
        self.assertEqual(len(self.pool.rows),2)
        self.assertRaises(fmt.Invalid,self.act,'import',method='replace',country='NL',text=DEMO)
        self.act('import',method='replace',country='NL',text=DEMO+'2',confirm=True)
        self.act('set',mode='round',region='NL')
        ticket = self.pool.choose()
        self.assertEqual(self.pool.rows[ticket[1]]['password'],'demo:only2')
        self.assertEqual(self.pool.choose(),ticket)
        self.assertRaises(fmt.Invalid,routing.Pool().choose)
        self.act('delete',ids=[ticket[1]],confirm=True)
        self.assertRaises(fmt.Invalid,self.pool.choose)
        direct = Mock()
        self.assertRaises(fmt.Invalid,self.pool.open,ticket,'',{},2,direct)
        direct.assert_not_called()

    def test_keyring_restart(self):
        store = {}
        def fake(action,key,rows=None):
            if action=='store':
                store[key] = rows
            elif action=='lookup':
                return store[key]
            else:
                del store[key]
        with patch.object(routing,'keyring',side_effect=fake):
            r = self.act('import',text=DEMO,remember=True)['rows'][0]
            self.act('set',mode='fixed',fixed=r['id'])
            restored = routing.Pool()
            self.assertEqual(restored.choose()[1], r['id'])
            self.assertEqual(restored.rows,self.pool.rows)
            self.act('delete',ids=[r['id']],confirm=True)
            self.assertFalse(store)

    def test_pause_until_explicit_route(self):
        self.act('import',text=DEMO)
        self.act('set',mode='round')
        q = Batch(LINK)
        q.pool = routing.Pool()
        with patch.object(media,'fetch_json',side_effect=fake_doc) as lookup, \
                patch.object(media,'open_media',side_effect=source):
            worker=threading.Thread(target=q.run,args=(self.path,),daemon=True)
            worker.start()
            try:
                self.assertTrue(q.pause_requested.wait(2))
                self.assertEqual(q.route_error,routing.NO_ROUTE)
                lookup.assert_not_called()
                q.pool.command(dict(op='set',mode='direct',revision=q.pool.revision))
                q.pause_requested.clear()
                worker.join(3)
                self.assertFalse(q.active)
                self.assertFalse(q.failed)
            finally:
                q.stop.set()

    def test_pinned_and_hidden_route(self):
        self.act('import',text=DEMO+'\n'+DEMO.replace('a.', 'b.'))
        self.act('set',mode='round')
        with patch.object(media,'fetch_json',side_effect=fake_doc):
            post=media.routed_lookup(LINK,self.pool)
        original=post['_route'][1]
        other=self.pool.choose()
        self.assertNotEqual(original,other)
        self.assertEqual(original,self.pool.choose())
        self.assertNotIn('_route',app.public_data('k',post))
        self.assertEqual(media.via_post(post,None,media._connection.get)[1],original)
        self.assertIsNone(media._connection.get())

    def test_throttle_and_access_denied(self):
        self.act('import',text=DEMO)
        self.act('set',mode='round')
        for code in (403,429):
            exc = HTTPError('https://api.fxtwitter.com/',code,'',{'Retry-After':'120'} if code==429 else {},None)
            with patch.object(proxy_net,'Stream',side_effect=exc) as req:
                self.assertRaises(media.Problem,media.routed_lookup,LINK,self.pool)
                self.assertEqual(req.call_count,1)
                self.assertFalse(self.pool.cool)
        self.assertGreater(self.pool.budget.next-time.monotonic(),118)
        self.assertRaises(fmt.Invalid,self.pool.budget.take,threading.Event())

    def test_global_clock_and_cancel(self):
        now=[0]
        stop=Mock()
        stop.is_set.return_value=False
        stop.wait.side_effect=lambda n: now.__setitem__(0,now[0]+n)
        budget=routing.Budget(lambda:now[0])
        self.assertTrue(budget.take(stop))
        self.assertTrue(budget.take(stop))
        budget.defer(15)
        self.assertTrue(budget.take(stop))
        self.assertEqual(now[0],16)
        stop.is_set.return_value=True
        self.assertFalse(budget.take(stop))
        with patch.object(routing.time,'time',return_value=1):
            self.assertEqual(routing.delay('Thu, 01 Jan 1970 00:01:00 GMT',0),59)

    def test_check_window(self):
        k=self.act('import',text=DEMO)['rows'][0]['id']
        now=int(time.time())
        self.pool.history[k]=[[now-2*routing.DAY,0,0],[now-8*routing.DAY,0,0]]
        with patch.object(proxy_net,'Stream',return_value=io.BytesIO()) as request:
            row=self.act('check',id=k)['rows'][0]
            self.assertEqual(request.call_args[0][1],routing.PROBE)
            self.assertEqual(row['week'],[1,2])
            self.assertEqual(row['day'],[1,1])

    def test_cooldown(self):
        k=self.act('import',text=DEMO)['rows'][0]['id']
        self.act('set',mode='fixed',fixed=k)
        with patch.object(proxy_net,'Stream',side_effect=OSError('secret')):
            result=self.act('check',id=k)
            self.assertNotIn('secret',str(result))
            self.assertTrue(result['rows'][0]['cooldown'])
            self.assertRaises(fmt.Invalid,self.pool.choose)

    def test_interrupted_queue_requires_consent_for_direct(self):
        import checkpoint
        q = Batch(LINK)
        self.act('import',text=DEMO)
        self.act('set',mode='round')
        q.pool = self.pool
        saved = checkpoint.Checkpoint()
        try:
            saved.start(q,self.path,{})
            self.assertNotIn(b'demo:only',saved.path.read_bytes())
        finally:
            saved.close()
        self.act('set',mode='direct')
        with app.Server(0,self.path) as srv:
            with self.assertRaisesRegex(media.Problem,'напрямую'):
                srv.action('batch_restore',{})
            self.assertIsNotNone(checkpoint.pending())
            srv.action('batch_discard',{})

    def test_mixed_auth_and_no_auth_standard(self):
        raw=DEMO+'\nb.example.org:1080\n'
        rows=[r for _,r in fmt.parse_rows(dict(text=raw))[0]]
        self.assertEqual(fmt.export(rows,{}),raw)

    def test_xray_process_contract(self):
        # A local executable validates the generated configuration and binds a
        # loopback listener. It never makes a connection to a VLESS server.
        script=self.path/'fixture.py'
        script.write_text('''#!/usr/bin/env python3
import json,socket,sys,time
assert sys.argv[1:]==['run','-format','json','-c','stdin:']
config=json.load(sys.stdin)
assert len(config['outbounds'])==1 and len(config['inbounds'])==1
inbound=config['inbounds'][0]
assert inbound['listen']=='127.0.0.1' and inbound['settings']['auth']=='password'
outbound=config['outbounds'][0]
assert outbound['protocol']=='vless'
assert outbound['settings']['address']=='2606:4700:4700::1111'
assert outbound['settings']['port']==443 and outbound['settings']['encryption']=='none'
assert outbound['streamSettings']['wsSettings']['path']=='/path'
sock=socket.socket()
sock.bind((inbound['listen'],inbound['port']))
sock.listen()
time.sleep(10)
''')
        script.chmod(0o700)
        row=dict(profile=VLESS)
        with patch.object(proxy_net.shutil,'which',return_value=str(script)):
            with proxy_net.xray(row,V6) as gateway:
                self.assertEqual(gateway['address'],'127.0.0.1')
                self.assertNotIn('11111111',str(gateway))
            import socket
            with self.assertRaises(OSError):
                socket.create_connection(('127.0.0.1',gateway['port']),timeout=.3)
        with patch.object(proxy_net.shutil,'which',return_value='/bin/false'):
            with self.assertRaises(fmt.Invalid):
                with proxy_net.xray(row,V6):
                    self.fail()

    def test_xray_exits_while_receiving_config(self):
        # Buffered writes can fail immediately or when close flushes the pipe.
        for operation in ('write', 'close'):
            with self.subTest(operation=operation):
                proc = Mock(stdout=None)
                proc.poll.return_value = 1
                getattr(proc.stdin, operation).side_effect = BrokenPipeError()
                with patch.object(proxy_net.shutil, 'which', return_value='/fixture/xray'), \
                        patch.object(proxy_net.subprocess, 'Popen', return_value=proc):
                    with self.assertRaises(fmt.Invalid) as error:
                        with proxy_net.xray(dict(profile=VLESS), V6):
                            self.fail('unexpected gateway')
                    self.assertEqual(str(error.exception), proxy_net.MISSING)
                    proc.stdin.close.assert_called()

    def test_locked_keyring_does_not_restore_direct(self):
        with patch.object(routing,'keyring',return_value=None):
            self.act('import',text=DEMO,remember=True)
            self.act('set',mode='round')
        with patch.object(routing,'keyring',side_effect=fmt.Invalid(routing.LOCKED)):
            pool=routing.Pool()
            self.assertTrue(pool.locked)
            self.assertRaises(fmt.Invalid,pool.choose)
        self.assertNotIn('demo:only',self.pool.path.read_text())
